# -*- coding: utf-8 -*-
import time
from odoo.tests.common import TransactionCase


class TestAutoSyncPermissions(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Menu = cls.env['ir.ui.menu']
        cls.Feature = cls.env['sgt.app.feature']
        cls.Tab = cls.env['sgt.app.tab']
        cls.User = cls.env['res.users']

        # Đảm bảo đồng bộ ban đầu
        cls.Feature.sudo().auto_sync_if_needed()

        # Tạo user thử nghiệm (Salesman) với context bỏ qua sync bên thứ ba
        cls.test_user = cls.User.with_context(
            no_hubspot_sync=True,
            mail_create_nolog=True,
            no_reset_password=True,
            tracking_disable=True,
        ).create({
            'name': 'Test Sync Salesman',
            'login': 'test_sync_salesman',
            'email': 'test_sync_salesman@test.com',
            'group_ids': [(6, 0, [cls.env.ref('base.group_user').id])],
        })

        # Lấy chức năng SALES_KPI
        cls.kpi_feature = cls.Feature.search([('code', '=', 'SALES_KPI')], limit=1)
        if not cls.kpi_feature:
            kpi_root = cls.Menu.search([('name', '=', 'Sales KPI'), ('parent_id', '=', False)], limit=1)
            cls.kpi_feature = cls.Feature.create({
                'name': 'Sales KPI',
                'code': 'SALES_KPI',
                'root_menu_id': kpi_root.id if kpi_root else False,
            })

        # Cấp chức năng SALES_KPI và các Tab hiện tại của nó cho test_user
        cls.test_user.write({
            'allowed_feature_ids': [(6, 0, [cls.kpi_feature.id])],
            'allowed_tab_ids': [(6, 0, cls.kpi_feature.tab_ids.ids)],
        })

    def test_01_auto_sync_on_new_menu_creation(self):
        """Kiểm tra khi một module hoặc hệ thống thêm Menu/Tab mới -> Phân quyền tự động cập nhật ngay."""
        root_menu = self.kpi_feature.root_menu_id
        self.assertTrue(root_menu, "Phải tìm thấy menu gốc của Sales KPI")

        initial_tab_count = len(self.test_user.allowed_tab_ids)

        # 1. Thêm một Menu con mới (giả lập module bổ sung thêm tab mới)
        new_menu = self.Menu.create({
            'name': 'Tab Mới Tự Động Phân Quyền',
            'parent_id': root_menu.id,
            'sequence': 999,
        })

        # 2. Kiểm tra Tab đã được tự động tạo trong sgt.app.tab
        tab = self.Tab.search([('menu_id', '=', new_menu.id)], limit=1)
        self.assertTrue(tab, "Tab nhỏ phải được tự động tạo trong sgt.app.tab khi có menu mới!")
        self.assertEqual(tab.feature_id, self.kpi_feature, "Tab nhỏ phải thuộc Chức năng Sales KPI")

        # 3. Kiểm tra user đã có Chức năng cha được TỰ ĐỘNG CẤP QUYỀN tab này mà không cần Admin thao tác tay
        self.assertIn(tab, self.test_user.allowed_tab_ids,
                      "User đã có Chức năng cha phải được TỰ ĐỘNG CẤP QUYỀN vào Tab mới tạo!")
        self.assertEqual(len(self.test_user.allowed_tab_ids), initial_tab_count + 1)

        # 4. Kiểm tra quyền của user khi reload web
        dept_access = self.env['ir.http'].get_department_access_info(self.test_user)
        self.assertIn(new_menu.id, dept_access.get('allowed_tab_menu_ids', []),
                      "session_info trên web client phải chứa ID của menu mới")
        self.assertIn(tab.code, dept_access.get('allowed_tab_codes', []),
                      "session_info trên web client phải chứa mã Tab mới")

        # 5. Dọn dẹp menu thử nghiệm
        new_menu.unlink()
        self.Feature.sudo().auto_sync_if_needed()
        orphan_tab = self.Tab.search([('id', '=', tab.id)])
        self.assertFalse(orphan_tab, "Tab mồ côi (khi menu bị xóa) phải được tự động dọn dẹp khỏi sgt.app.tab")

    def test_02_web_reload_sync_performance(self):
        """Đo lường thời gian chạy auto_sync_if_needed khi web reload để đảm bảo không làm chậm hệ thống."""
        start_time = time.time()
        for _ in range(10):
            self.Feature.sudo().auto_sync_if_needed()
        elapsed = (time.time() - start_time) / 10.0
        # Elapsed time mỗi lần kiểm tra phải cực nhanh (< 50ms)
        self.assertLess(elapsed, 0.05, f"auto_sync_if_needed quá chậm: {elapsed:.4f}s")
