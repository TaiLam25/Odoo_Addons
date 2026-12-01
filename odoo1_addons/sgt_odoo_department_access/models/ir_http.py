# -*- coding: utf-8 -*-
import logging
from odoo import models

_logger = logging.getLogger(__name__)


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def get_department_access_info(self, user=None):
        """
        Tính toán cấu trúc dữ liệu phân quyền chi tiết của người dùng.
        Hàm này có thể được gọi độc lập từ RPC, Unit Test hoặc từ session_info.
        """
        user = user or self.env.user
        is_admin = user.id in (1, 2) or user.has_group('base.group_system')

        # Lấy danh sách ID menu gốc của các chức năng được phép
        allowed_root_menu_ids = user.allowed_feature_ids.mapped('root_menu_id').ids
        # Lấy danh sách Tab nhỏ được phép và toàn bộ các menu/action con thuộc các tab này
        tab_menus = user.allowed_tab_ids.mapped('menu_id')
        if tab_menus:
            all_tab_menus = self.env['ir.ui.menu'].sudo().search([('id', 'child_of', tab_menus.ids)])
        else:
            all_tab_menus = self.env['ir.ui.menu']

        allowed_tab_menu_ids = all_tab_menus.ids
        allowed_tab_action_ids = [m.action.id for m in all_tab_menus if m.action]
        allowed_tab_action_ids.extend([t.action_id.id for t in user.allowed_tab_ids if t.action_id])
        allowed_tab_action_ids = list(set(allowed_tab_action_ids))
        allowed_feature_codes = user.allowed_feature_ids.mapped('code')
        allowed_tab_codes = user.allowed_tab_ids.mapped('code')

        # Cờ thẩm quyền (hỗ trợ cả cấu hình động lẫn nhóm quyền Odoo chuẩn)
        can_crm = is_admin or ('CRM' in allowed_feature_codes) or user.has_group('sales_team.group_sale_salesman') or user.has_group('sales_team.group_sale_manager')
        can_hr = is_admin or ('HRM' in allowed_feature_codes) or ('EMPLOYEES' in allowed_feature_codes) or user.has_group('hr.group_hr_user') or user.has_group('hr.group_hr_manager')

        return {
            'is_admin': is_admin,
            'department_id': user.department_id.id if user.department_id else False,
            'department_name': user.department_id.name if user.department_id else '',
            'job_id': user.job_id.id if user.job_id else False,
            'job_title': user.job_id.name or user.job_title if user.job_id else (user.job_title or ''),
            'has_custom_permissions': bool(user.allowed_feature_ids or user.allowed_tab_ids),
            'allowed_feature_codes': allowed_feature_codes,
            'allowed_root_menu_ids': allowed_root_menu_ids,
            'allowed_tab_codes': allowed_tab_codes,
            'allowed_tab_menu_ids': allowed_tab_menu_ids,
            'allowed_tab_action_ids': allowed_tab_action_ids,
            'can_crm': bool(can_crm),
            'can_hr': bool(can_hr),
        }

    def session_info(self):
        """
        Bổ sung thông tin phân quyền chi tiết (Chức năng lớn & Tab nhỏ) vào session_info
        để giao diện web client (OWL) nhận diện và kiểm soát tức thì quyền hạn của người dùng.
        Đồng thời tự động phát hiện và đồng bộ các tính năng / tab mới khi web reload.
        """
        # Tự động đồng bộ các tính năng / tab mới từ hệ thống vào phân quyền khi web reload
        if 'sgt.app.feature' in self.env and 'sgt.app.tab' in self.env:
            try:
                self.env['sgt.app.feature'].sudo().auto_sync_if_needed()
            except Exception as e:
                _logger.warning("Auto sync error on session_info: %s", e)

        res = super().session_info()
        res['department_access'] = self.get_department_access_info(self.env.user)
        return res
