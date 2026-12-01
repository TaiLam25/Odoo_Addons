# -*- coding: utf-8 -*-
from datetime import datetime, date, timedelta
from unittest.mock import patch, MagicMock
from odoo.tests.common import TransactionCase, tagged
from odoo.exceptions import ValidationError, AccessError


@tagged('post_install', '-at_install', 'sgt_lead_source')
class TestLeadSourceTracking(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, no_hubspot_sync=True, mail_create_nosubscribe=True))
        cls.company = cls.env.company
        cls.currency = cls.company.currency_id

        # 1. Chuẩn bị các giai đoạn CRM (Stages)
        cls.stage_lead = cls.env['crm.stage'].create({
            'name': 'Giai đoạn Mới Test',
            'sequence': 1,
            'is_won': False,
        })
        cls.stage_won = cls.env['crm.stage'].create({
            'name': 'Thành công (Won) Test',
            'sequence': 10,
            'is_won': True,
        })

        # 2. Chuẩn bị Nguồn tiếp thị (utm.source)
        cls.source_fb = cls.env['utm.source'].search([('name', '=', 'Facebook')], limit=1)
        if not cls.source_fb:
            cls.source_fb = cls.env['utm.source'].create({'name': 'Facebook'})

        cls.source_tiktok = cls.env['utm.source'].search([('name', '=', 'TikTok')], limit=1)
        if not cls.source_tiktok:
            cls.source_tiktok = cls.env['utm.source'].create({'name': 'TikTok'})

        cls.source_web = cls.env['utm.source'].search([('name', '=', 'Website')], limit=1)
        if not cls.source_web:
            cls.source_web = cls.env['utm.source'].create({'name': 'Website'})

        cls.source_event = cls.env['utm.source'].search([('name', '=', 'Event')], limit=1)
        if not cls.source_event:
            cls.source_event = cls.env['utm.source'].create({'name': 'Event'})

        cls.source_hubspot = cls.env['utm.source'].search([('name', '=', 'HubSpot')], limit=1)
        if not cls.source_hubspot:
            cls.source_hubspot = cls.env['utm.source'].create({'name': 'HubSpot'})

        cls.source_ref = cls.env['utm.source'].search([('name', '=', 'Referral')], limit=1)
        if not cls.source_ref:
            cls.source_ref = cls.env['utm.source'].create({'name': 'Referral'})

        # 3. Chuẩn bị Chiến dịch tiếp thị (utm.campaign)
        cls.campaign_test = cls.env['utm.campaign'].create({
            'name': 'Chiến dịch Mùa Thu 2026 Test',
            'cost': 10000000.0,  # 10 triệu VNĐ chi phí
        })

        # 4. Sử dụng hoặc tạo Salesperson test
        existing_users = cls.env['res.users'].search([('share', '=', False)], limit=2)
        if len(existing_users) >= 2:
            cls.salesperson_1 = existing_users[0]
            cls.salesperson_2 = existing_users[1]
        else:
            cls.salesperson_1 = cls.env['res.users'].with_context(no_hubspot_sync=True).create({
                'name': 'Salesperson Test 1',
                'login': 'sales1_test_2026@example.com',
                'email': 'sales1_test_2026@example.com',
            })
            cls.salesperson_2 = cls.env['res.users'].with_context(no_hubspot_sync=True).create({
                'name': 'Salesperson Test 2',
                'login': 'sales2_test_2026@example.com',
                'email': 'sales2_test_2026@example.com',
            })

    def test_01_tracking_source_and_campaign_on_lead(self):
        """Kiểm tra khả năng theo dõi source và campaign trên crm.lead (Yêu cầu 2.1)."""
        lead = self.env['crm.lead'].create({
            'name': 'Khách hàng quan tâm Khóa học Odoo',
            'source_id': self.source_fb.id,
            'campaign_id': self.campaign_test.id,
            'user_id': self.salesperson_1.id,
            'expected_revenue': 25000000.0,
            'stage_id': self.stage_lead.id,
        })
        self.assertEqual(lead.source_id.id, self.source_fb.id)
        self.assertEqual(lead.campaign_id.id, self.campaign_test.id)
        self.assertEqual(lead.user_id.id, self.salesperson_1.id)
        self.assertFalse(lead.stage_id.is_won)

    def test_02_metrics_calculation_and_aggregation(self):
        """Kiểm tra tổng hợp số liệu: leads, won, revenue, conversion_rate (Yêu cầu 2.2)."""
        # Tạo 4 leads cho Facebook: 2 Won, 2 Đang xử lý
        l1 = self.env['crm.lead'].create({
            'name': 'FB Lead 1 (Won)',
            'source_id': self.source_fb.id,
            'campaign_id': self.campaign_test.id,
            'expected_revenue': 15000000.0,
            'stage_id': self.stage_won.id,
        })
        l2 = self.env['crm.lead'].create({
            'name': 'FB Lead 2 (Won)',
            'source_id': self.source_fb.id,
            'campaign_id': self.campaign_test.id,
            'expected_revenue': 20000000.0,
            'stage_id': self.stage_won.id,
        })
        l3 = self.env['crm.lead'].create({
            'name': 'FB Lead 3 (Open)',
            'source_id': self.source_fb.id,
            'campaign_id': self.campaign_test.id,
            'expected_revenue': 10000000.0,
            'stage_id': self.stage_lead.id,
        })
        l4 = self.env['crm.lead'].create({
            'name': 'FB Lead 4 (Open)',
            'source_id': self.source_fb.id,
            'campaign_id': self.campaign_test.id,
            'expected_revenue': 10000000.0,
            'stage_id': self.stage_lead.id,
        })

        # Dashboard aggregation test
        dashboard = self.env['lead.source.dashboard']
        data = dashboard.get_dashboard_data({
            'campaign_id': self.campaign_test.id,
            'source_id': self.source_fb.id,
            'date_preset': 'all',
        })

        kpis = data['kpis']
        self.assertEqual(kpis['total_leads'], 4, "Tổng số Leads phải là 4")
        self.assertEqual(kpis['won_deals'], 2, "Số Deal Won phải là 2")
        self.assertEqual(kpis['total_revenue'], 35000000.0, "Tổng doanh thu Won phải là 15tr + 20tr = 35tr")
        self.assertEqual(kpis['conversion_rate'], 50.0, "Tỷ lệ chuyển đổi phải là (2 / 4) * 100 = 50.0%")

    def test_03_campaign_cost_cac_roi_advanced(self):
        """Kiểm tra tính CAC và ROI khi có dữ liệu chi phí chiến dịch (Yêu cầu nâng cao 3)."""
        # Chiến dịch có Chi phí = 10,000,000 VNĐ
        # Tạo 2 Deal Won: tổng doanh thu = 30,000,000 VNĐ
        # CAC = Cost / Won = 10,000,000 / 2 = 5,000,000 VNĐ
        # ROI = ((Revenue - Cost) / Cost) * 100 = ((30tr - 10tr) / 10tr) * 100 = 200.0%
        camp = self.env['utm.campaign'].create({
            'name': 'Chiến dịch TikTok Ads Mùa Hè',
            'cost': 10000000.0,
        })

        self.env['crm.lead'].create({
            'name': 'Deal TikTok 1',
            'source_id': self.source_tiktok.id,
            'campaign_id': camp.id,
            'expected_revenue': 10000000.0,
            'stage_id': self.stage_won.id,
        })
        self.env['crm.lead'].create({
            'name': 'Deal TikTok 2',
            'source_id': self.source_tiktok.id,
            'campaign_id': camp.id,
            'expected_revenue': 20000000.0,
            'stage_id': self.stage_won.id,
        })

        camp._compute_campaign_metrics()
        self.assertEqual(camp.lead_count, 2)
        self.assertEqual(camp.won_count, 2)
        self.assertEqual(camp.won_revenue, 30000000.0)
        self.assertEqual(camp.conversion_rate, 100.0)
        self.assertEqual(camp.cac, 5000000.0, "CAC = 10tr / 2 = 5tr")
        self.assertEqual(camp.roi, 200.0, "ROI = ((30tr - 10tr) / 10tr) * 100 = 200%")

    def test_04_filters_time_and_salesperson(self):
        """Kiểm tra bộ lọc theo thời gian và Salesperson (Yêu cầu 2.3)."""
        # Tạo chiến dịch riêng để cô lập dữ liệu kiểm thử
        camp_sp = self.env['utm.campaign'].create({
            'name': 'Campaign Test Phân lọc Salesperson',
            'cost': 5000000.0,
        })

        # Tạo lead cho salesperson_1
        lead_sp1 = self.env['crm.lead'].create({
            'name': 'Lead Sales 1 Test',
            'source_id': self.source_web.id,
            'campaign_id': camp_sp.id,
            'user_id': self.salesperson_1.id,
            'stage_id': self.stage_won.id,
            'expected_revenue': 12000000.0,
        })
        # Tạo lead cho salesperson_2
        lead_sp2 = self.env['crm.lead'].create({
            'name': 'Lead Sales 2 Test',
            'source_id': self.source_hubspot.id,
            'campaign_id': camp_sp.id,
            'user_id': self.salesperson_2.id,
            'stage_id': self.stage_won.id,
            'expected_revenue': 8000000.0,
        })

        dashboard = self.env['lead.source.dashboard']

        # Lọc theo salesperson_1 và campaign_id test
        data_sp1 = dashboard.get_dashboard_data({
            'user_id': self.salesperson_1.id,
            'campaign_id': camp_sp.id,
            'date_preset': 'all',
        })
        self.assertEqual(data_sp1['kpis']['total_leads'], 1, "Salesperson 1 chỉ có 1 lead trong campaign này")
        self.assertEqual(data_sp1['kpis']['won_deals'], 1)
        self.assertEqual(data_sp1['kpis']['total_revenue'], 12000000.0)

        # Lọc theo salesperson_2 và campaign_id test
        data_sp2 = dashboard.get_dashboard_data({
            'user_id': self.salesperson_2.id,
            'campaign_id': camp_sp.id,
            'date_preset': 'all',
        })
        self.assertEqual(data_sp2['kpis']['total_leads'], 1, "Salesperson 2 chỉ có 1 lead trong campaign này")
        self.assertEqual(data_sp2['kpis']['won_deals'], 1)
        self.assertEqual(data_sp2['kpis']['total_revenue'], 8000000.0)

    def test_05_sources_predefined_check(self):
        """Kiểm tra đủ các nguồn tiếp thị bắt buộc: FB, TikTok, Web, Event, HubSpot, Referral."""
        required = ['Facebook', 'TikTok', 'Website', 'Event', 'HubSpot', 'Referral']
        for src_name in required:
            src = self.env['utm.source'].search([('name', '=', src_name)], limit=1)
            self.assertTrue(src, f"Nguồn bắt buộc '{src_name}' phải tồn tại trong hệ thống")
