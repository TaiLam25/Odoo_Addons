# -*- coding: utf-8 -*-
from datetime import datetime, timedelta
from odoo.tests.common import TransactionCase
from odoo import fields


class TestCustomerJourneyTracking(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Partner = cls.env['res.partner']
        cls.Lead = cls.env['crm.lead']
        cls.SaleOrder = cls.env['sale.order']
        cls.AccountMove = cls.env['account.move']
        cls.JourneyEvent = cls.env['sgt.customer.journey.event']
        cls.JourneyTransition = cls.env['sgt.customer.journey.transition']

        # Lấy industry nếu có (do sgt_odoo_contact_business_profile yêu cầu khi is_company=True)
        industry = cls.env['res.partner.industry'].search([], limit=1)
        partner_vals = {
            'name': 'Công ty Test Hành Trình Khách Hàng',
            'is_company': True,
            'email': 'journey_test@example.com',
        }
        if industry:
            partner_vals['industry_id'] = industry.id

        cls.partner = cls.Partner.create(partner_vals)

    def test_01_lead_and_deal_lifecycle_events(self):
        """Kiểm tra ghi nhận sự kiện Lead -> Deal -> Won."""
        # 1. Tạo Lead
        lead = self.Lead.create({
            'name': 'Lead Khảo Sát Dự Án ERP',
            'partner_id': self.partner.id,
            'type': 'lead',
        })
        event_lead = self.JourneyEvent.search([
            ('customer_id', '=', self.partner.id),
            ('event_type', '=', 'lead_created'),
            ('record_id', '=', lead.id)
        ])
        self.assertTrue(event_lead, "Sự kiện lead_created phải được tự động ghi nhận.")
        self.assertEqual(event_lead.stage, 'lead')

        # 2. Chuyển thành Opportunity (Deal)
        lead.write({'type': 'opportunity'})
        event_deal = self.JourneyEvent.search([
            ('customer_id', '=', self.partner.id),
            ('event_type', '=', 'deal_created'),
            ('record_id', '=', lead.id)
        ])
        self.assertTrue(event_deal, "Sự kiện deal_created phải được ghi nhận khi chuyển sang Opportunity.")

        # 3. Won
        stage_won = self.env['crm.stage'].search([('is_won', '=', True)], limit=1)
        if stage_won:
            lead.write({'stage_id': stage_won.id})
            event_won = self.JourneyEvent.search([
                ('customer_id', '=', self.partner.id),
                ('event_type', '=', 'deal_won'),
                ('record_id', '=', lead.id)
            ])
            self.assertTrue(event_won, "Sự kiện deal_won phải được ghi nhận khi stage là Won.")

    def test_02_sale_order_and_repeat_purchase_events(self):
        """Kiểm tra ghi nhận sự kiện Báo giá, Xác nhận đơn và Mua lại (Repeat Purchase)."""
        # 1. Tạo Báo giá đầu tiên
        so1 = self.SaleOrder.create({
            'partner_id': self.partner.id,
        })
        event_quote = self.JourneyEvent.search([
            ('customer_id', '=', self.partner.id),
            ('event_type', '=', 'quotation_created'),
            ('record_id', '=', so1.id)
        ])
        self.assertTrue(event_quote, "Sự kiện quotation_created phải được ghi nhận khi tạo đơn bán.")

        # 2. Xác nhận đơn bán hàng lần 1 (Sale Confirmed)
        so1.action_confirm()
        event_sale1 = self.JourneyEvent.search([
            ('customer_id', '=', self.partner.id),
            ('event_type', '=', 'sale_confirmed'),
            ('record_id', '=', so1.id)
        ])
        self.assertTrue(event_sale1, "Sự kiện sale_confirmed phải được ghi nhận cho đơn đầu tiên.")
        self.assertEqual(event_sale1.stage, 'sale')

        # 3. Tạo và xác nhận đơn bán hàng lần 2 (Repeat Purchase)
        so2 = self.SaleOrder.create({
            'partner_id': self.partner.id,
        })
        so2.action_confirm()
        event_repeat = self.JourneyEvent.search([
            ('customer_id', '=', self.partner.id),
            ('event_type', '=', 'repeat_sale_confirmed'),
            ('record_id', '=', so2.id)
        ])
        self.assertTrue(event_repeat, "Đơn thứ 2 trở đi phải được ghi nhận là repeat_sale_confirmed.")
        self.assertEqual(event_repeat.stage, 'repeat_purchase')

        # Kiểm tra trạng thái trên Contact profile
        self.partner._compute_journey_status()
        self.assertTrue(self.partner.journey_has_repeat_purchase, "Partner phải được gắn cờ đã mua lại.")
        self.assertEqual(self.partner.journey_current_stage, 'repeat_purchase')

    def test_03_deduplication_and_safe_record_opening(self):
        """Kiểm tra cơ chế chống trùng event và mở bản ghi an toàn."""
        # Gọi log_event trùng lặp 3 lần liên tiếp
        e1 = self.JourneyEvent.log_event(
            customer_id=self.partner.id,
            stage='deal',
            event_type='deal_won',
            record_model='res.partner',
            record_id=self.partner.id,
        )
        e2 = self.JourneyEvent.log_event(
            customer_id=self.partner.id,
            stage='deal',
            event_type='deal_won',
            record_model='res.partner',
            record_id=self.partner.id,
        )
        self.assertEqual(e1.id, e2.id, "log_event phải trả về bản ghi cũ, không được tạo trùng.")

        # Kiểm tra action_open_record
        action = e1.action_open_record()
        self.assertIsInstance(action, dict)
        self.assertEqual(action.get('res_model'), 'res.partner')
        self.assertEqual(action.get('res_id'), self.partner.id)

    def test_04_transition_duration_and_bottleneck_detection(self):
        """Kiểm tra tính toán thời gian chuyển đổi và nhận diện điểm nghẽn (Bottleneck)."""
        base_time = datetime(2026, 10, 1, 8, 0, 0)
        time_lead = base_time
        time_contact = base_time + timedelta(hours=12) # 0.5 ngày
        time_deal = base_time + timedelta(days=2)      # 1.5 ngày
        time_sale = base_time + timedelta(days=52)     # 50 ngày (Lâu nhất toàn hệ thống -> Bottleneck)
        time_inv = base_time + timedelta(days=53)      # 1 ngày

        # Tạo lead test
        lead = self.Lead.create({
            'name': 'Dự Án Test Chuyển Đổi',
            'partner_id': self.partner.id,
            'type': 'lead',
        })

        # Ghi các event có mốc thời gian xác định
        e_l = self.JourneyEvent.create({
            'customer_id': self.partner.id,
            'stage': 'lead',
            'event_type': 'lead_created',
            'name': 'Lead',
            'record_model': 'crm.lead',
            'record_id': lead.id,
            'datetime': time_lead,
            'lead_id': lead.id,
        })
        e_c = self.JourneyEvent.create({
            'customer_id': self.partner.id,
            'stage': 'contact',
            'event_type': 'contact_linked',
            'name': 'Contact',
            'record_model': 'crm.lead',
            'record_id': lead.id,
            'datetime': time_contact,
            'lead_id': lead.id,
        })
        e_d = self.JourneyEvent.create({
            'customer_id': self.partner.id,
            'stage': 'deal',
            'event_type': 'deal_created',
            'name': 'Deal',
            'record_model': 'crm.lead',
            'record_id': lead.id,
            'datetime': time_deal,
            'lead_id': lead.id,
        })
        e_s = self.JourneyEvent.create({
            'customer_id': self.partner.id,
            'stage': 'sale',
            'event_type': 'sale_confirmed',
            'name': 'Sale',
            'record_model': 'crm.lead',
            'record_id': lead.id,
            'datetime': time_sale,
            'lead_id': lead.id,
        })
        e_i = self.JourneyEvent.create({
            'customer_id': self.partner.id,
            'stage': 'invoice',
            'event_type': 'invoice_posted',
            'name': 'Invoice',
            'record_model': 'crm.lead',
            'record_id': lead.id,
            'datetime': time_inv,
            'lead_id': lead.id,
        })

        # Chạy tính toán transitions
        self.JourneyTransition._update_transitions_for_partner(self.partner.id, lead_id=lead.id)

        transitions = self.JourneyTransition.search([('customer_id', '=', self.partner.id)])
        self.assertTrue(len(transitions) >= 4, "Phải sinh ra đủ 4 bước chuyển đổi.")

        t_deal_to_sale = transitions.filtered(lambda t: t.transition_type == 'deal_to_sale')
        self.assertTrue(t_deal_to_sale, "Bước Deal -> Sale phải tồn tại.")
        self.assertEqual(t_deal_to_sale.duration_days, 50.0, "Deal -> Sale phải có thời gian đúng 50 ngày.")

        # Bước lâu nhất (50 ngày) phải là Bottleneck
        self.assertTrue(t_deal_to_sale.is_bottleneck, "Bước deal_to_sale phải được đánh dấu là Bottleneck.")

        # Kiểm tra hiển thị Bottleneck trên hồ sơ Contact
        self.partner._compute_journey_status()
        self.partner._compute_journey_bottleneck()
        self.assertTrue(self.partner.journey_has_bottleneck, "Partner phải được gắn cờ có điểm nghẽn.")
        self.assertTrue(bool(self.partner.journey_bottleneck_description), "Partner phải có mô tả chi tiết điểm nghẽn.")
