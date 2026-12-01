from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    crm_recycle_unit = fields.Selection(
        [
            ('seconds', 'Giây (Seconds - để test nhanh)'),
            ('minutes', 'Phút (Minutes)'),
            ('days', 'Ngày (Days - chạy thực tế)'),
        ],
        string='Đơn vị thời gian lưu trong Lost',
        default='seconds',
        config_parameter='sgt_crm_lost_recycle.recycle_unit',
        help='Chọn đơn vị tính thời gian deal lưu lại trong Mark Lost trước khi tự động tái sinh.',
    )
    crm_recycle_value = fields.Integer(
        string='Thời gian chờ trong Lost',
        default=28,
        config_parameter='sgt_crm_lost_recycle.recycle_value',
        help='Số lượng giây/phút/ngày deal phải lưu trong Mark Lost (Đủ dữ liệu) trước khi được tái sinh.',
    )

