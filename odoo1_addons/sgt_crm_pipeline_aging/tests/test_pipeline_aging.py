# -*- coding: utf-8 -*-
from datetime import timedelta
from odoo import fields
from odoo.tests.common import TransactionCase


class TestPipelineAging(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.stage_new = cls.env['crm.stage'].create({
            'name': 'Stage Test Mới',
            'max_days': 5,
            'sequence': 1,
        })
        cls.stage_qual = cls.env['crm.stage'].create({
            'name': 'Stage Test Đủ Điều Kiện',
            'max_days': 10,
            'sequence': 2,
        })
        cls.stage_won = cls.env['crm.stage'].create({
            'name': 'Stage Test Won',
            'max_days': 0,
            'is_won': True,
            'sequence': 3,
        })

        cls.sales_manager = cls.env['res.users'].create({
            'name': 'Manager Test',
            'login': 'manager_test@example.com',
            'email': 'manager_test@example.com',
        })
        cls.sales_user = cls.env['res.users'].create({
            'name': 'Salesperson Test',
            'login': 'sales_test@example.com',
            'email': 'sales_test@example.com',
        })

        cls.stage_new.alert_manager_id = cls.sales_manager

    def test_01_create_lead_entered_stage_date(self):
        """Kiểm tra thời điểm vào stage khi tạo lead mới"""
        lead = self.env['crm.lead'].create({
            'name': 'Deal Test Aging 01',
            'stage_id': self.stage_new.id,
            'user_id': self.sales_user.id,
            'expected_revenue': 10000000,
        })
        self.assertTrue(lead.entered_stage_date, "entered_stage_date phải được khởi tạo khi tạo mới deal")
        self.assertEqual(lead.stage_age_days, 0, "Số ngày ở stage khi vừa tạo phải bằng 0")
        self.assertFalse(lead.is_stage_overdue, "Deal vừa tạo không thể bị quá hạn")
        self.assertEqual(lead.aging_bracket, 'bracket_1', "Deal 0 ngày phải thuộc bracket_1 (0-7 ngày)")
        self.assertEqual(lead.stage_status_label, 'TRONG HẠN')

    def test_02_stage_change_updates_entered_date(self):
        """Kiểm tra thời điểm vào stage khi chuyển sang stage khác"""
        lead = self.env['crm.lead'].create({
            'name': 'Deal Test Aging 02',
            'stage_id': self.stage_new.id,
        })
        first_date = lead.entered_stage_date

        # Chuyển sang stage khác
        lead.write({'stage_id': self.stage_qual.id})
        self.assertEqual(lead.stage_id.id, self.stage_qual.id)
        self.assertEqual(lead.previous_stage_id.id, self.stage_new.id, "Phải lưu stage liền trước")
        self.assertEqual(lead.previous_stage_entered_date, first_date, "Phải lưu thời điểm vào stage liền trước")

    def test_03_stage_aging_and_overdue_calculation(self):
        """Kiểm tra tính toán số ngày và phát hiện quá hạn"""
        lead = self.env['crm.lead'].create({
            'name': 'Deal Test Overdue 03',
            'stage_id': self.stage_new.id, # max_days = 5
        })
        
        # Giả lập thời gian vào stage cách đây 8 ngày (quá hạn 3 ngày)
        past_date = fields.Datetime.now() - timedelta(days=8)
        lead.write({'entered_stage_date': past_date})
        lead._compute_stage_aging()

        self.assertEqual(lead.stage_age_days, 8, "Số ngày ở stage phải là 8")
        self.assertTrue(lead.is_stage_overdue, "Deal 8 ngày ở stage có hạn 5 ngày phải bị quá hạn")
        self.assertEqual(lead.overdue_days, 3, "Số ngày quá hạn phải bằng 8 - 5 = 3")
        self.assertEqual(lead.aging_bracket, 'bracket_2', "8 ngày phải thuộc bracket_2 (8-14 ngày)")
        self.assertEqual(lead.stage_status_label, 'QUÁ HẠN')

    def test_04_grace_period_handling(self):
        """Kiểm tra thời gian ân hạn kéo nhầm và kéo về trong 60 phút"""
        initial_date = fields.Datetime.now() - timedelta(days=3)
        lead = self.env['crm.lead'].create({
            'name': 'Deal Test Grace Period',
            'stage_id': self.stage_new.id,
            'entered_stage_date': initial_date,
        })

        # Kéo nhầm sang stage_qual
        lead.write({'stage_id': self.stage_qual.id})
        self.assertEqual(lead.stage_id.id, self.stage_qual.id)

        # Kéo ngược lại stage_new ngay lập tức
        lead.write({'stage_id': self.stage_new.id})
        self.assertEqual(lead.stage_id.id, self.stage_new.id)
        # Thời điểm vào stage phải được khôi phục về initial_date
        self.assertEqual(lead.entered_stage_date, initial_date, "Phải giữ nguyên mốc thời gian cũ trong thời gian ân hạn")

    def test_05_won_lead_not_overdue(self):
        """Deal đã Won không bao giờ bị tính quá hạn"""
        lead = self.env['crm.lead'].create({
            'name': 'Deal Test Won 05',
            'stage_id': self.stage_won.id,
            'entered_stage_date': fields.Datetime.now() - timedelta(days=50),
        })
        lead._compute_stage_aging()
        self.assertFalse(lead.is_stage_overdue, "Deal ở stage Won không bị tính quá hạn")
        self.assertEqual(lead.stage_status_label, 'ĐÃ KẾT THÚC')

    def test_06_cron_creates_activity_for_manager(self):
        """Kiểm tra scheduled action tự động tạo activity cảnh báo cho Manager"""
        lead = self.env['crm.lead'].create({
            'name': 'Deal Test Cron 06',
            'stage_id': self.stage_new.id, # alert_manager_id = self.sales_manager
            'user_id': self.sales_user.id,
            'expected_revenue': 50000000,
            'entered_stage_date': fields.Datetime.now() - timedelta(days=12),
        })
        
        # Chạy cron job
        self.env['crm.lead']._cron_update_pipeline_aging_and_alert()

        # Kiểm tra xem có activity cảnh báo được tạo không
        activity = self.env['mail.activity'].search([
            ('res_model', '=', 'crm.lead'),
            ('res_id', '=', lead.id),
            ('user_id', '=', self.sales_manager.id),
        ])
        self.assertTrue(activity, "Cron job phải tạo mail.activity cảnh báo cho Sales Manager")
        self.assertIn('[CẢNH BÁO QUÁ HẠN]', activity.summary)
        self.assertIn('<b>CẢNH BÁO DEAL QUÁ HẠN TẠI GIAI ĐOẠN</b>', activity.note)

        # Chạy cron lần 2 trong cùng ngày -> không được sinh trùng lặp
        self.env['crm.lead']._cron_update_pipeline_aging_and_alert()
        activity_count = self.env['mail.activity'].search_count([
            ('res_model', '=', 'crm.lead'),
            ('res_id', '=', lead.id),
            ('user_id', '=', self.sales_manager.id),
        ])
        self.assertEqual(activity_count, 1, "Cron job không được tạo trùng activity cảnh báo trong cùng ngày")
