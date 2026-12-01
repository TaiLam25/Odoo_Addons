from odoo import api, fields, models


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    gearea_history_ids = fields.One2many(
        'gearea.crm.stage.history', 'lead_id', string='Lịch sử stage',
    )
    source_lead = fields.Selection(
        [
            ('name_card', 'Name Card'),
            ('online', 'Online'),
            ('offline', 'Offline'),
        ],
        string='Source Lead',
        index=True,
        tracking=True,
        help='Nguồn khách hàng: Name Card, Online hoặc Offline',
    )
    source_detail = fields.Char(
        string='Chi tiết nguồn',
        help='Thông tin chi tiết về nguồn (link, chiến dịch, sự kiện, v.v.)',
    )
    source_name_card = fields.Char(string='Name Card')
    source_online = fields.Char(string='Online')
    source_offline = fields.Char(string='Offline')

    def write(self, vals):
        if 'stage_id' in vals:
            for lead in self:
                if lead.stage_id.id != vals['stage_id']:
                    self.env['gearea.crm.stage.history'].sudo().create({
                        'lead_id': lead.id,
                        'stage_from_id': lead.stage_id.id if lead.stage_id else False,
                        'stage_to_id': vals['stage_id'],
                        'changed_at': fields.Datetime.now(),
                    })
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        leads = super().create(vals_list)
        for lead in leads:
            if lead.stage_id:
                self.env['gearea.crm.stage.history'].sudo().create({
                    'lead_id': lead.id,
                    'stage_from_id': False,
                    'stage_to_id': lead.stage_id.id,
                    'changed_at': lead.create_date or fields.Datetime.now(),
                })
        return leads
