# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo import fields


class TestSalesCommission(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Commission = cls.env['sgt.commission']
        cls.Rule = cls.env['sgt.commission.rule']
        cls.Tier = cls.env['sgt.commission.rule.tier']
        cls.SaleOrder = cls.env['sale.order']
        cls.AccountMove = cls.env['account.move']
        cls.CrmLead = cls.env['crm.lead']
        cls.User = cls.env['res.users']

        # Tạo người dùng kiểm thử
        user_ctx = {
            'no_hubspot_sync': True,
            'mail_create_nolog': True,
            'no_reset_password': True,
            'tracking_disable': True,
        }
        cls.salesman_1 = cls.User.with_context(user_ctx).create({
            'name': 'Salesman One',
            'login': 'salesman_one_test',
            'email': 'salesman_one_test@sgt.vn',
            'group_ids': [(6, 0, [cls.env.ref('base.group_user').id,
                                  cls.env.ref('sales_team.group_sale_salesman').id])],
        })
        cls.salesman_2 = cls.User.with_context(user_ctx).create({
            'name': 'Salesman Two',
            'login': 'salesman_two_test',
            'email': 'salesman_two_test@sgt.vn',
            'group_ids': [(6, 0, [cls.env.ref('base.group_user').id,
                                  cls.env.ref('sales_team.group_sale_salesman').id])],
        })
        cls.sales_manager = cls.User.with_context(user_ctx).create({
            'name': 'Sales Manager Test',
            'login': 'sales_manager_test',
            'email': 'sales_manager_test@sgt.vn',
            'group_ids': [(6, 0, [cls.env.ref('base.group_user').id,
                                  cls.env.ref('sales_team.group_sale_manager').id])],
        })
        cls.accountant = cls.User.with_context(user_ctx).create({
            'name': 'Accountant Test',
            'login': 'accountant_test',
            'email': 'accountant_test@sgt.vn',
            'group_ids': [(6, 0, [cls.env.ref('base.group_user').id,
                                  cls.env.ref('account.group_account_invoice').id])],
        })

        # Khách hàng & Sản phẩm kiểm thử
        cls.partner = cls.env['res.partner'].with_context(user_ctx).create({
            'name': 'Khách hàng Kiểm Thử Commission',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Sản phẩm Test Commission',
            'list_price': 1000000.0,
            'standard_price': 600000.0,
            'type': 'service',
        })

    def test_01_flat_rule_and_sale_order_confirmation(self):
        """Kiểm tra quy tắc hoa hồng cố định khi xác nhận Đơn bán hàng."""
        # 1. Tạo quy tắc hoa hồng 5% khi xác nhận đơn bán hàng, min_amount = 10,000,000
        rule = self.Rule.create({
            'name': 'Rule Sale Confirmed 5%',
            'trigger_source': 'sale_confirmed',
            'calculation_basis': 'untaxed',
            'rule_type': 'flat',
            'rate': 5.0,
            'min_amount': 10000000.0,
            'apply_to': 'all',
        })

        # 2. Đơn hàng dưới ngưỡng (5,000,000 < 10,000,000) -> Không sinh hoa hồng
        order_low = self.SaleOrder.create({
            'partner_id': self.partner.id,
            'user_id': self.salesman_1.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 5,
                'price_unit': 1000000.0,
            })],
        })
        order_low.action_confirm()
        self.assertEqual(len(order_low.commission_ids), 0,
                         "Đơn hàng dưới ngưỡng min_amount không được phát sinh hoa hồng")

        # 3. Đơn hàng đạt ngưỡng (20,000,000 >= 10,000,000) -> Sinh hoa hồng đúng 5% = 1,000,000
        order_ok = self.SaleOrder.create({
            'partner_id': self.partner.id,
            'user_id': self.salesman_1.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 20,
                'price_unit': 1000000.0,
            })],
        })
        order_ok.action_confirm()
        self.assertEqual(len(order_ok.commission_ids), 1, "Phải sinh 1 bản ghi hoa hồng")
        comm = order_ok.commission_ids[0]
        self.assertEqual(comm.user_id, self.salesman_1)
        self.assertEqual(comm.commission_amount, 1000000.0)
        self.assertEqual(comm.state, 'draft')

        # 4. Kiểm tra chống tính trùng (Idempotent): gọi lại không tạo thêm bản ghi
        order_ok._generate_sale_order_commissions()
        self.assertEqual(len(order_ok.commission_ids), 1, "Chạy lại không được tạo bản ghi trùng lặp")

    def test_02_tiered_marginal_commission_calculation(self):
        """Kiểm tra chính xác công thức bậc lũy tiến từng phần (Tiered Marginal)."""
        rule = self.Rule.create({
            'name': 'Rule Tiered Marginal Test',
            'trigger_source': 'invoice_paid',
            'rule_type': 'tiered',
            'apply_to': 'all',
        })
        # Bậc 1: 0 - 50,000,000 -> 2%
        self.Tier.create({
            'rule_id': rule.id,
            'sequence': 10,
            'amount_from': 0.0,
            'amount_to': 50000000.0,
            'rate': 2.0,
        })
        # Bậc 2: 50,000,000 - 100,000,000 -> 3%
        self.Tier.create({
            'rule_id': rule.id,
            'sequence': 20,
            'amount_from': 50000000.0,
            'amount_to': 100000000.0,
            'rate': 3.0,
        })
        # Bậc 3: > 100,000,000 -> 5%
        self.Tier.create({
            'rule_id': rule.id,
            'sequence': 30,
            'amount_from': 100000000.0,
            'amount_to': 0.0,
            'rate': 5.0,
        })

        # Test doanh thu 120,000,000:
        # Bậc 1 (50tr * 2% = 1tr)
        # Bậc 2 (50tr * 3% = 1.5tr)
        # Bậc 3 (20tr * 5% = 1tr)
        # Tổng hoa hồng kỳ vọng = 3,500,000
        comm_amount, applied_rate = rule.compute_commission_amount(120000000.0)
        self.assertEqual(comm_amount, 3500000.0, "Số tiền hoa hồng tính theo bậc lũy tiến từng phần phải là 3,500,000")
        self.assertAlmostEqual(applied_rate, 2.92, places=2)

    def test_03_invoice_partial_payment_commission(self):
        """Kiểm tra tính hoa hồng theo các đợt thanh toán từng phần trên hóa đơn."""
        rule = self.Rule.create({
            'name': 'Rule Invoice Paid 10%',
            'trigger_source': 'invoice_paid',
            'calculation_basis': 'untaxed',
            'rule_type': 'flat',
            'rate': 10.0,
            'apply_to': 'all',
        })

        # Tạo hóa đơn 100,000,000
        invoice = self.AccountMove.create({
            'move_type': 'out_invoice',
            'partner_id': self.partner.id,
            'invoice_user_id': self.salesman_1.id,
            'invoice_date': fields.Date.context_today(self),
            'invoice_line_ids': [(0, 0, {
                'product_id': self.product.id,
                'quantity': 100,
                'price_unit': 1000000.0,
                'tax_ids': False,
            })],
        })
        invoice.action_post()
        self.assertEqual(invoice.amount_total, 100000000.0)

        # Giả lập thanh toán đợt 1: Trả 30,000,000 (còn nợ 70,000,000)
        invoice.amount_residual = 70000000.0
        invoice.payment_state = 'partial'
        invoice._generate_invoice_commissions()

        self.assertEqual(len(invoice.commission_ids), 1)
        c1 = invoice.commission_ids[0]
        self.assertEqual(c1.commission_base_amount, 30000000.0)
        self.assertEqual(c1.commission_amount, 3000000.0)
        self.assertEqual(c1.partial_payment_ratio, 0.3)

        # Chạy lại khi chưa thanh toán thêm -> Không sinh bản ghi trùng
        invoice._generate_invoice_commissions()
        self.assertEqual(len(invoice.commission_ids), 1)

        # Giả lập thanh toán đợt 2: Trả nốt 70,000,000 (còn nợ 0)
        invoice.amount_residual = 0.0
        invoice.payment_state = 'paid'
        invoice._generate_invoice_commissions()

        self.assertEqual(len(invoice.commission_ids), 2)
        c2 = invoice.commission_ids.sorted('id')[1]
        self.assertEqual(c2.commission_base_amount, 70000000.0)
        self.assertEqual(c2.commission_amount, 7000000.0)
        self.assertEqual(c2.partial_payment_ratio, 0.7)

        # Tổng hoa hồng 2 đợt phải đúng 10,000,000 (10% của 100,000,000)
        self.assertEqual(sum(invoice.commission_ids.mapped('commission_amount')), 10000000.0)

    def test_04_crm_deal_won_and_lost(self):
        """Kiểm tra hoa hồng từ Deal CRM Won và xử lý khi bị hủy/Lost."""
        rule = self.Rule.create({
            'name': 'Rule CRM Won 3%',
            'trigger_source': 'crm_won',
            'rule_type': 'flat',
            'rate': 3.0,
            'apply_to': 'all',
        })

        lead = self.CrmLead.create({
            'name': 'Cơ hội phần mềm ERP',
            'partner_id': self.partner.id,
            'user_id': self.salesman_2.id,
            'expected_revenue': 50000000.0,
            'probability': 50.0,
        })
        self.assertEqual(len(lead.commission_ids), 0)

        # Chuyển sang Thắng (probability = 100) -> Tự động sinh hoa hồng 3% = 1,500,000
        lead.write({'probability': 100.0})
        self.assertEqual(len(lead.commission_ids), 1)
        comm = lead.commission_ids[0]
        self.assertEqual(comm.commission_amount, 1500000.0)
        self.assertEqual(comm.state, 'draft')

        # Deal bị hủy/chuyển thành Lost (probability = 0) -> Bản ghi Draft tự động Cancelled
        lead.write({'probability': 0.0})
        self.assertEqual(comm.state, 'cancelled')

    def test_05_workflow_approval_and_security_permissions(self):
        """Kiểm tra quy trình duyệt (Draft -> Approved -> Paid) và phân quyền server-side."""
        rule = self.Rule.create({
            'name': 'Rule Workflow Test',
            'trigger_source': 'sale_confirmed',
            'rate': 5.0,
            'apply_to': 'all',
        })
        order = self.SaleOrder.create({
            'partner_id': self.partner.id,
            'user_id': self.salesman_1.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 10,
                'price_unit': 1000000.0,
            })],
        })
        order.action_confirm()
        comm = order.commission_ids[0]
        self.assertEqual(comm.state, 'draft')

        # 1. Nhân viên Sales thường không thể tự duyệt hoa hồng của mình -> Bị chặn AccessError
        with self.assertRaises(AccessError):
            comm.with_user(self.salesman_1).action_approve()

        # 2. Quản lý Sales duyệt hoa hồng -> Hợp lệ
        comm.with_user(self.sales_manager).action_approve()
        self.assertEqual(comm.state, 'approved')
        self.assertEqual(comm.approved_by, self.sales_manager)

        # 3. Quản lý Sales không thể tự xác nhận chi trả (quyền chi trả của Kế toán) -> Bị chặn AccessError
        with self.assertRaises(AccessError):
            comm.with_user(self.sales_manager).action_paid()

        # 4. Kế toán xác nhận chi trả -> Hợp lệ
        comm.with_user(self.accountant).write({'payment_reference': 'UNC-99881'})
        comm.with_user(self.accountant).action_paid()
        self.assertEqual(comm.state, 'paid')
        self.assertEqual(comm.paid_by, self.accountant)

    def test_06_record_rules_salesman_isolation(self):
        """Kiểm tra Record Rules: Nhân viên chỉ nhìn thấy hoa hồng của chính mình."""
        comm_1 = self.Commission.create({
            'user_id': self.salesman_1.id,
            'trigger_source': 'sale_confirmed',
            'commission_amount': 500000.0,
            'state': 'draft',
            'unique_code': 'TEST_COMM_USER_1',
        })
        comm_2 = self.Commission.create({
            'user_id': self.salesman_2.id,
            'trigger_source': 'sale_confirmed',
            'commission_amount': 800000.0,
            'state': 'draft',
            'unique_code': 'TEST_COMM_USER_2',
        })

        # Salesman 1 chỉ thấy hoa hồng của mình, không thấy của Salesman 2
        user_1_comms = self.Commission.with_user(self.salesman_1).search([])
        self.assertIn(comm_1, user_1_comms)
        self.assertNotIn(comm_2, user_1_comms)

        # Salesman 2 chỉ thấy hoa hồng của mình, không thấy của Salesman 1
        user_2_comms = self.Commission.with_user(self.salesman_2).search([])
        self.assertIn(comm_2, user_2_comms)
        self.assertNotIn(comm_1, user_2_comms)

    def test_07_cron_recompute_commissions_safe_execution(self):
        """Kiểm tra Cron tự động quét và tính toán chạy an toàn không lỗi."""
        # Gọi trực tiếp cron
        self.Commission._cron_recompute_commissions()
        # Không có ngoại lệ phát sinh
        self.assertTrue(True)
