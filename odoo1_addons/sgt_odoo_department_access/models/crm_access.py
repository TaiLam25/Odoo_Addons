# -*- coding: utf-8 -*-
from odoo import models, api, _
from odoo.exceptions import AccessError


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    def check_access(self, operation):
        """
        Bảo vệ mô hình crm.lead ở tầng backend.
        Nếu người dùng không được cấp quyền Chức năng CRM và không phải Admin,
        từ chối truy cập với thông báo tiếng Việt rõ ràng.
        """
        user = self.env.user
        is_admin = user.id in (1, 2) or user.has_group('base.group_system')
        has_crm_feature = 'CRM' in user.allowed_feature_ids.mapped('code')
        has_crm_group = user.has_group('sales_team.group_sale_salesman') or user.has_group('sales_team.group_sale_manager')

        if not is_admin and not has_crm_feature and not has_crm_group:
            raise AccessError(_("Bạn không có quyền truy cập chức năng Quản lý Khách hàng (CRM)! Vui lòng liên hệ Quản trị viên."))
        return super().check_access(operation)
