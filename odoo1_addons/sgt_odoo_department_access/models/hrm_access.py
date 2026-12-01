# -*- coding: utf-8 -*-
from odoo import models, api, _
from odoo.exceptions import AccessError


class HrmEmployee(models.Model):
    _inherit = 'hrm.employee'

    def check_access(self, operation):
        """
        Bảo vệ mô hình hrm.employee ở tầng backend.
        Nếu người dùng không được cấp quyền Chức năng HRM và không phải Admin,
        từ chối truy cập với thông báo tiếng Việt rõ ràng.
        """
        user = self.env.user
        is_admin = user.id in (1, 2) or user.has_group('base.group_system')
        has_hr_feature = any(c in ('HRM', 'EMPLOYEES') for c in user.allowed_feature_ids.mapped('code'))
        has_hr_group = user.has_group('hr.group_hr_user') or user.has_group('hr.group_hr_manager')

        if not is_admin and not has_hr_feature and not has_hr_group:
            raise AccessError(_("Bạn không có quyền truy cập chức năng Quản lý Nhân sự (HRM)! Vui lòng liên hệ Quản trị viên."))
        return super().check_access(operation)
