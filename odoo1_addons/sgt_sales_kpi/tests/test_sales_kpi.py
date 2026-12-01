# -*- coding: utf-8 -*-
from datetime import date, datetime, time
from odoo.tests.common import TransactionCase
from odoo.exceptions import ValidationError, AccessError, UserError


class TestSalesKpi(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.currency = cls.company.currency_id

        # Tạo nhóm Sales và người dùng kiểm thử
        cls.team_sales = cls.env['crm.team'].create({
            'name': 'Đội Kinh Doanh SGT Test',
            'company_id': cls.company.id,
        })

        # Nhân viên Sales 1 (Chỉ có quyền salesman)
        cls.user_salesman_1 = cls.env['res.users'].create({
            'name': 'Nguyễn Văn Kinh Doanh 1',
            'login': 'test_salesman_1@sgt.vn',
            'email': 'salesman1@sgt.vn',
            'group_ids': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.env.ref('sales_team.group_sale_salesman').id,
            ])],
            'company_id': cls.company.id,
        })

        # Nhân viên Sales 2 (Chỉ có quyền salesman)
        cls.user_salesman_2 = cls.env['res.users'].create({
            'name': 'Trần Thị Kinh Doanh 2',
            'login': 'test_salesman_2@sgt.vn',
            'email': 'salesman2@sgt.vn',
            'group_ids': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.env.ref('sales_team.group_sale_salesman').id,
            ])],
            'company_id': cls.company.id,
        })

        # Quản lý Sales (Có quyền group_sale_manager)
        cls.user_manager = cls.env['res.users'].create({
            'name': 'Lê Quản Lý Sales',
            'login': 'test_sales_manager@sgt.vn',
            'email': 'manager_sales@sgt.vn',
            'group_ids': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.env.ref('sales_team.group_sale_manager').id,
            ])],
            'company_id': cls.company.id,
        })

        cls.team_sales.write({
            'user_id': cls.user_manager.id,
            'member_ids': [(4, cls.user_salesman_1.id), (4, cls.user_salesman_2.id), (4, cls.user_manager.id)]
        })

        # Khách hàng mẫu
        cls.partner = cls.env['res.partner'].create({
            'name': 'Công ty Khách Hàng Test',
            'company_id': cls.company.id,
        })

        # Sản phẩm mẫu
        cls.product = cls.env['product.product'].create({
            'name': 'Dịch vụ Tư vấn Triển khai Odoo',
            'list_price': 10000000.0,
            'type': 'service',
        })

    def _create_sale_order(self, user, date_order, amount_untaxed, state='sale'):
        """Helper tạo đơn hàng mẫu"""
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'user_id': user.id,
            'team_id': self.team_sales.id,
            'date_order': date_order,
            'company_id': self.company.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': amount_untaxed,
            })]
        })
        if state == 'sale':
            order.action_confirm()
            order.write({'date_order': date_order})
            order._sync_sales_kpi()
        elif state == 'cancel':
            order.action_confirm()
            order.write({'date_order': date_order})
            order.action_cancel()
        elif state == 'sent':
            order.write({'state': 'sent', 'date_order': date_order})
        elif state == 'draft':
            order.write({'date_order': date_order})
        return order

    def test_01_mandatory_kpi_creation_and_dates(self):
        """Kiểm tra tạo KPI, tự động sinh ngày bắt đầu/kết thúc, tên mã và nhóm sales"""
        kpi = self.env['sgt.sales.kpi'].with_user(self.user_manager).create({
            'user_id': self.user_salesman_1.id,
            'period_year': 2026,
            'period_month': '10',
            'target_amount': 100000000.0,
        })
        self.assertEqual(kpi.period, '2026-10')
        self.assertEqual(kpi.date_from, date(2026, 10, 1))
        self.assertEqual(kpi.date_to, date(2026, 10, 31))
        self.assertEqual(kpi.name, f"KPI/2026-10/{self.user_salesman_1.name}")
        self.assertEqual(kpi.team_id.id, self.team_sales.id)
        self.assertEqual(kpi.state, 'confirmed')
        self.assertEqual(kpi.actual_amount, 0.0)
        self.assertEqual(kpi.remaining_amount, 100000000.0)
        self.assertEqual(kpi.achievement_rate, 0.0)
        self.assertTrue(kpi.is_alert)
        self.assertEqual(kpi.alert_state, 'danger')

    def test_02_duplicate_kpi_prevention(self):
        """Ngăn chặn tạo 2 bản ghi KPI cho cùng 1 nhân viên trong cùng kỳ đánh giá"""
        self.env['sgt.sales.kpi'].with_user(self.user_manager).create({
            'user_id': self.user_salesman_1.id,
            'period_year': 2026,
            'period_month': '11',
            'target_amount': 50000000.0,
        })
        with self.assertRaises(Exception):
            with self.cr.savepoint():
                self.env['sgt.sales.kpi'].with_user(self.user_manager).create({
                    'user_id': self.user_salesman_1.id,
                    'period_year': 2026,
                    'period_month': '11',
                    'target_amount': 60000000.0,
                })

    def test_03_target_zero_safe_handling(self):
        """Xử lý an toàn khi target = 0 (không chia cho 0)"""
        kpi = self.env['sgt.sales.kpi'].with_user(self.user_manager).create({
            'user_id': self.user_salesman_2.id,
            'period_year': 2026,
            'period_month': '05',
            'target_amount': 0.0,
        })
        self.assertEqual(kpi.achievement_rate, 0.0)
        self.assertEqual(kpi.remaining_amount, 0.0)
        self.assertFalse(kpi.is_alert)

        # Tạo đơn hàng 10,000,000 trong tháng 5/2026
        self._create_sale_order(
            user=self.user_salesman_2,
            date_order=datetime(2026, 5, 15, 10, 0, 0),
            amount_untaxed=10000000.0,
            state='sale'
        )
        kpi.action_refresh_kpi()
        self.assertEqual(kpi.actual_amount, 10000000.0)
        self.assertEqual(kpi.achievement_rate, 100.0)
        self.assertEqual(kpi.remaining_amount, 0.0)

    def test_04_eligible_sales_order_calculation(self):
        """Kiểm tra chỉ tính đơn hàng hợp lệ: đúng nhân viên, đúng kỳ, trạng thái 'sale', loại draft/sent/cancel"""
        kpi = self.env['sgt.sales.kpi'].with_user(self.user_manager).create({
            'user_id': self.user_salesman_1.id,
            'period_year': 2026,
            'period_month': '08',
            'target_amount': 100000000.0,
        })

        # 1. Đơn hàng hợp lệ #1: Tháng 8/2026, state='sale', salesman 1 -> 40,000,000
        self._create_sale_order(self.user_salesman_1, datetime(2026, 8, 5, 9, 0), 40000000.0, state='sale')

        # 2. Đơn hàng hợp lệ #2: Tháng 8/2026, state='sale', salesman 1 -> 20,000,000
        self._create_sale_order(self.user_salesman_1, datetime(2026, 8, 25, 15, 0), 20000000.0, state='sale')

        # 3. Đơn hàng nháp (draft): Tháng 8/2026 -> PHẢI LOẠI TRỪ
        self._create_sale_order(self.user_salesman_1, datetime(2026, 8, 10, 10, 0), 30000000.0, state='draft')

        # 4. Báo giá đã gửi (sent): Tháng 8/2026 -> PHẢI LOẠI TRỪ
        self._create_sale_order(self.user_salesman_1, datetime(2026, 8, 12, 11, 0), 25000000.0, state='sent')

        # 5. Đơn hàng đã hủy (cancel): Tháng 8/2026 -> PHẢI LOẠI TRỪ
        self._create_sale_order(self.user_salesman_1, datetime(2026, 8, 18, 14, 0), 50000000.0, state='cancel')

        # 6. Đơn hàng tháng khác (Tháng 9/2026): state='sale' -> PHẢI LOẠI TRỪ
        self._create_sale_order(self.user_salesman_1, datetime(2026, 9, 2, 8, 30), 80000000.0, state='sale')

        # 7. Đơn hàng của nhân viên khác (salesman 2) trong tháng 8/2026 -> PHẢI LOẠI TRỪ
        self._create_sale_order(self.user_salesman_2, datetime(2026, 8, 20, 10, 0), 70000000.0, state='sale')

        # Đồng bộ KPI
        kpi.action_refresh_kpi()

        # Tổng hợp lệ: 40,000,000 + 20,000,000 = 60,000,000
        self.assertEqual(kpi.actual_amount, 60000000.0)
        self.assertEqual(kpi.order_count, 2)
        self.assertEqual(kpi.remaining_amount, 40000000.0)
        self.assertEqual(kpi.achievement_rate, 60.0)
        self.assertTrue(kpi.is_alert)
        self.assertEqual(kpi.alert_state, 'danger')

    def test_05_kpi_alert_and_status_changes(self):
        """Kiểm tra các ngưỡng cảnh báo: <80% (danger), 80-99.9% (warning), 100-120% (success), >120% (exceeded)"""
        kpi = self.env['sgt.sales.kpi'].with_user(self.user_manager).create({
            'user_id': self.user_salesman_1.id,
            'period_year': 2026,
            'period_month': '07',
            'target_amount': 100000000.0,
        })
        self.assertEqual(kpi.alert_state, 'danger')
        self.assertTrue(kpi.is_alert)

        # Đạt 85% -> warning
        self._create_sale_order(self.user_salesman_1, datetime(2026, 7, 10, 9, 0), 85000000.0, state='sale')
        kpi.action_refresh_kpi()
        self.assertEqual(kpi.achievement_rate, 85.0)
        self.assertEqual(kpi.alert_state, 'warning')
        self.assertTrue(kpi.is_alert)

        # Thêm đơn hàng đạt 105% -> success
        self._create_sale_order(self.user_salesman_1, datetime(2026, 7, 20, 9, 0), 20000000.0, state='sale')
        kpi.action_refresh_kpi()
        self.assertEqual(kpi.achievement_rate, 105.0)
        self.assertEqual(kpi.alert_state, 'success')
        self.assertFalse(kpi.is_alert)

        # Thêm đơn hàng đạt 130% -> exceeded
        self._create_sale_order(self.user_salesman_1, datetime(2026, 7, 25, 9, 0), 25000000.0, state='sale')
        kpi.action_refresh_kpi()
        self.assertEqual(kpi.achievement_rate, 130.0)
        self.assertEqual(kpi.alert_state, 'exceeded')
        self.assertFalse(kpi.is_alert)

    def test_06_order_lifecycle_sync(self):
        """Kiểm tra thay đổi trạng thái hoặc giá trị đơn hàng tự động cập nhật số liệu KPI"""
        kpi = self.env['sgt.sales.kpi'].with_user(self.user_manager).create({
            'user_id': self.user_salesman_1.id,
            'period_year': 2026,
            'period_month': '06',
            'target_amount': 100000000.0,
        })
        self.assertEqual(kpi.actual_amount, 0.0)

        # Báo giá nháp không làm tăng KPI
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'user_id': self.user_salesman_1.id,
            'team_id': self.team_sales.id,
            'date_order': datetime(2026, 6, 15, 10, 0),
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 50000000.0,
            })]
        })
        self.assertEqual(kpi.actual_amount, 0.0)

        # Xác nhận đơn hàng -> KPI tự động cập nhật lên 50,000,000
        order.action_confirm()
        order.write({'date_order': datetime(2026, 6, 15, 10, 0)})
        order._sync_sales_kpi()
        self.assertEqual(kpi.actual_amount, 50000000.0)

        # Hủy đơn hàng -> KPI tự động giảm về 0
        order.action_cancel()
        order._sync_sales_kpi()
        self.assertEqual(kpi.actual_amount, 0.0)

    def test_07_forecast_and_ranking(self):
        """Kiểm tra dự báo doanh số cuối tháng và xếp hạng nhân viên có xử lý đồng hạng"""
        kpi1 = self.env['sgt.sales.kpi'].with_user(self.user_manager).create({
            'user_id': self.user_salesman_1.id,
            'period_year': 2026,
            'period_month': '04',
            'target_amount': 100000000.0,
        })
        kpi2 = self.env['sgt.sales.kpi'].with_user(self.user_manager).create({
            'user_id': self.user_salesman_2.id,
            'period_year': 2026,
            'period_month': '04',
            'target_amount': 100000000.0,
        })

        # Salesman 1: 100tr -> 100%
        self._create_sale_order(self.user_salesman_1, datetime(2026, 4, 10, 10, 0), 100000000.0, state='sale')
        # Salesman 2: 80tr -> 80%
        self._create_sale_order(self.user_salesman_2, datetime(2026, 4, 15, 10, 0), 80000000.0, state='sale')

        kpi1.action_refresh_kpi()
        kpi2.action_refresh_kpi()

        self.assertEqual(kpi1.rank, 1)
        self.assertEqual(kpi2.rank, 2)

        # Dự báo cho kỳ đã qua (tháng 4/2026) bằng đúng actual
        self.assertEqual(kpi1.forecast_amount, 100000000.0)
        self.assertEqual(kpi2.forecast_amount, 80000000.0)

    def test_08_security_acls_and_rules(self):
        """Kiểm tra phân quyền: Salesman chỉ xem KPI của chính mình, không được sửa; Manager toàn quyền"""
        kpi1 = self.env['sgt.sales.kpi'].with_user(self.user_manager).create({
            'user_id': self.user_salesman_1.id,
            'period_year': 2026,
            'period_month': '03',
            'target_amount': 50000000.0,
        })
        kpi2 = self.env['sgt.sales.kpi'].with_user(self.user_manager).create({
            'user_id': self.user_salesman_2.id,
            'period_year': 2026,
            'period_month': '03',
            'target_amount': 70000000.0,
        })

        # Salesman 1 chỉ thấy KPI của mình trong kỳ này
        kpis_salesman_1 = self.env['sgt.sales.kpi'].with_user(self.user_salesman_1).search([('period', '=', '2026-03')])
        self.assertIn(kpi1, kpis_salesman_1)
        self.assertNotIn(kpi2, kpis_salesman_1)

        # Salesman 1 cố tình đọc kpi2 trực tiếp -> Bị chặn bởi Record Rule
        with self.assertRaises(AccessError):
            with self.cr.savepoint():
                kpi2.with_user(self.user_salesman_1).read(['target_amount'])

        # Salesman 1 không được phép tạo mới KPI -> Bị chặn bởi AccessError
        with self.assertRaises(AccessError):
            with self.cr.savepoint():
                self.env['sgt.sales.kpi'].with_user(self.user_salesman_1).create({
                    'user_id': self.user_salesman_1.id,
                    'period_year': 2026,
                    'period_month': '02',
                    'target_amount': 10000000.0,
                })

        # Salesman 1 không được phép sửa target_amount -> Bị chặn bởi AccessError
        with self.assertRaises(AccessError):
            with self.cr.savepoint():
                kpi1.with_user(self.user_salesman_1).write({'target_amount': 200000000.0})

        # Manager nhìn thấy và quản lý được cả 2 KPI
        kpis_manager = self.env['sgt.sales.kpi'].with_user(self.user_manager).search([('period', '=', '2026-03')])
        self.assertIn(kpi1, kpis_manager)
        self.assertIn(kpi2, kpis_manager)
