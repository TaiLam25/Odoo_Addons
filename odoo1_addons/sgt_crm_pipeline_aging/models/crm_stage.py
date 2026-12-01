# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class CrmStage(models.Model):
    _inherit = 'crm.stage'

    max_days = fields.Integer(
        string='Số ngày tối đa (SLA)',
        default=7,
        help='Số ngày tối đa deal được phép nằm tại giai đoạn này trước khi bị tính là quá hạn.',
    )
    alert_manager_id = fields.Many2one(
        'res.users',
        string='Quản lý nhận cảnh báo',
        help='Quản lý kinh doanh nhận cảnh báo khi deal quá hạn tại giai đoạn này. Nếu để trống, hệ thống sẽ gửi cho Trưởng nhóm kinh doanh hoặc Quản trị viên.',
    )

    @api.constrains('max_days')
    def _check_max_days(self):
        for stage in self:
            if stage.max_days < 0:
                raise ValidationError('Số ngày tối đa (SLA) không được là số âm.')
