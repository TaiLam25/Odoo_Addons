from odoo import fields, models


class CrmStage(models.Model):
    _inherit = 'crm.stage'

    is_lost = fields.Boolean(
        string='Stage Thất bại (Lost)',
        default=False,
        help='Đánh dấu stage này là trạng thái kết thúc thất bại (deal đóng, không tính tuổi tồn đọng).',
    )
