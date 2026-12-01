from odoo import fields, models


class GeareaCrmStageHistory(models.Model):
    _name = 'gearea.crm.stage.history'
    _description = 'Lịch sử chuyển stage của Deal'
    _order = 'changed_at asc, id asc'

    lead_id = fields.Many2one('crm.lead', string='Lead', required=True, ondelete='cascade', index=True)
    stage_from_id = fields.Many2one('crm.stage', string='Stage cũ', ondelete='cascade')
    stage_to_id = fields.Many2one('crm.stage', string='Stage mới', ondelete='cascade')
    changed_at = fields.Datetime(string='Thời điểm chuyển', default=fields.Datetime.now, required=True, index=True)
    user_id = fields.Many2one('res.users', string='Người thực hiện', default=lambda self: self.env.user)
