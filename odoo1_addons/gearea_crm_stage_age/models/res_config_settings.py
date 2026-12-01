from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    stage_age_yellow_days = fields.Integer(
        string='Ngưỡng màu Vàng (ngày)',
        config_parameter='gearea_crm_stage_age.yellow_days',
        default=5,
        help='Số ngày deal nằm ở stage trước khi chuyển sang màu Vàng (cảnh báo tồn đọng).',
    )
    stage_age_red_days = fields.Integer(
        string='Ngưỡng màu Đỏ (ngày)',
        config_parameter='gearea_crm_stage_age.red_days',
        default=14,
        help='Số ngày deal nằm ở stage trước khi chuyển sang màu Đỏ (tồn đọng quá hạn).',
    )
    stage_age_grace_minutes = fields.Integer(
        string='Thời gian ân hạn kéo nhầm (phút)',
        config_parameter='gearea_crm_stage_age.grace_minutes',
        default=60,
        help='Nếu kéo sang stage khác rồi kéo về trong khoảng thời gian này thì không reset số ngày.',
    )
    stage_age_unit = fields.Selection(
        [
            ('days', 'Ngày (Chạy thực tế)'),
            ('minutes', 'Phút (Kiểm thử demo)'),
        ],
        string='Đơn vị tính tuổi deal',
        config_parameter='gearea_crm_stage_age.unit',
        default='minutes',
        help='Chọn Ngày khi áp dụng chính thức, hoặc Phút để kiểm thử tính năng.',
    )
