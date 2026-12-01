from odoo import _, api, fields, models


class CrmBinRestoreWizardLine(models.TransientModel):
    _name = 'sgt.crm.bin.restore.wizard.line'
    _description = 'CRM-010 Restore Wizard Line'

    wizard_id = fields.Many2one('sgt.crm.bin.restore.wizard', required=True, ondelete='cascade')
    selected = fields.Boolean(string=' ', default=False)
    lead_id = fields.Many2one('crm.lead', string='Deal', required=True, ondelete='cascade', readonly=True)
    sgt_trash_source_funnel_id = fields.Many2one(
        related='lead_id.sgt_trash_source_funnel_id', string='Funnel', readonly=True)
    name = fields.Char(related='lead_id.name', string='Deal', readonly=True)
    partner_name = fields.Char(related='lead_id.partner_name', string='Company', readonly=True)
    contact_name = fields.Char(related='lead_id.contact_name', string='Contact', readonly=True)
    phone = fields.Char(related='lead_id.phone', string='Phone', readonly=True)
    email_from = fields.Char(related='lead_id.email_from', string='Email', readonly=True)
    stage_id = fields.Many2one(related='lead_id.stage_id', string='CRM Stage', readonly=True)
    sgt_crm002_step = fields.Selection(related='lead_id.sgt_crm002_step', string='Data Stage', readonly=True)
    sgt_crm002_sale_stage_id = fields.Many2one(
        related='lead_id.sgt_crm002_sale_stage_id', string='Sale Stage', readonly=True)
    company_currency = fields.Many2one(
        related='lead_id.company_currency', string='Currency', readonly=True)
    expected_revenue = fields.Monetary(
        related='lead_id.expected_revenue', currency_field='company_currency',
        string='Expected Revenue', readonly=True)
    user_id = fields.Many2one(related='lead_id.user_id', string='Salesperson', readonly=True)
    source_id = fields.Many2one(related='lead_id.source_id', string='Source', readonly=True)
    tag_ids = fields.Many2many(related='lead_id.tag_ids', string='Tags', readonly=True)
    sgt_crm002_stage_since = fields.Datetime(
        related='lead_id.sgt_crm002_stage_since', string='Stage Since', readonly=True)
    sgt_trash_entered_at = fields.Datetime(
        related='lead_id.sgt_trash_entered_at', string='Moved to Bin At', readonly=True)


class CrmBinRestoreWizard(models.TransientModel):
    _name = 'sgt.crm.bin.restore.wizard'
    _description = 'CRM-010 Bulk Restore Deals from Bin'

    @api.model
    def _get_funnel_filter_selection(self):
        options = [('all', 'All')]
        funnels = self.env['sgt.crm002.service']._visible_funnels().sorted(lambda f: (f.sequence, f.id))
        for f in funnels:
            options.append((str(f.id), f.name))
        return options

    funnel_filter = fields.Selection(
        selection='_get_funnel_filter_selection',
        string='Funnel Filter',
        default='all',
        required=True,
    )
    deal_count = fields.Integer(string='Selected Deals', compute='_compute_deal_count')
    line_ids = fields.One2many('sgt.crm.bin.restore.wizard.line', 'wizard_id', string='Deals in Bin')

    @api.depends('line_ids.selected')
    def _compute_deal_count(self):
        for rec in self:
            rec.deal_count = len(rec.line_ids.filtered('selected'))

    def _eligible_leads_domain(self, funnel=None):
        svc = self.env['sgt.crm002.service']
        if funnel:
            svc._check_funnel(funnel)
            domain = list(svc._bin_count_domain(funnel))
        else:
            domain = [('sgt_in_trash', '=', True)]
            if not svc._sees_all():
                visible_ids = svc._visible_funnels().ids
                domain.append(('sgt_trash_source_funnel_id', 'in', visible_ids))
        user = self.env.user
        is_manager = (
            user.has_group('base.group_system')
            or user.has_group('sales_team.group_sale_manager')
            or user.has_group('sales_team.group_sale_salesman_all_leads')
        )
        if not is_manager:
            domain.append(('user_id', '=', user.id))
        return domain

    @api.onchange('funnel_filter')
    def _onchange_funnel_filter(self):
        funnel = None
        if self.funnel_filter and self.funnel_filter != 'all':
            funnel = self.env['sgt.crm002.funnel'].sudo().browse(int(self.funnel_filter))
            if not funnel.exists():
                funnel = None
        leads = self.env['crm.lead'].search(self._eligible_leads_domain(funnel))
        self.line_ids = [(5, 0, 0)] + [(0, 0, {'lead_id': l.id, 'selected': False}) for l in leads]

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        code = self.env.context.get('sgt_bin_funnel_code')
        funnel = None
        if code:
            funnel = self.env['sgt.crm002.funnel'].sudo().search(
                [('code', '=', code), ('active', '=', True)], limit=1)
            if funnel:
                res['funnel_filter'] = str(funnel.id)
        if 'funnel_filter' not in res:
            res['funnel_filter'] = 'all'
        leads = self.env['crm.lead'].search(self._eligible_leads_domain(funnel))
        res['line_ids'] = [(0, 0, {'lead_id': l.id, 'selected': False}) for l in leads]
        return res

    def _reopen_self(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Restore Deals'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'view_id': self.env.ref('sgt_crm_bin.view_crm_bin_restore_wizard_form').id,
            'target': 'new',
        }

    def action_select_all(self):
        self.ensure_one()
        self.line_ids.write({'selected': True})
        return self._reopen_self()

    def action_clear_all(self):
        self.ensure_one()
        self.line_ids.write({'selected': False})
        return self._reopen_self()

    def action_restore_selected(self):
        self.ensure_one()
        selected_leads = self.line_ids.filtered('selected').mapped('lead_id')
        if not selected_leads:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Deals Selected'),
                    'message': _('Please tick at least one deal to restore.'),
                    'type': 'warning',
                    'sticky': False,
                },
            }
        return selected_leads.action_open_restore_confirm_wizard()


class CrmBinRestoreConfirmWizard(models.TransientModel):
    _name = 'sgt.crm.bin.restore.confirm.wizard'
    _description = 'CRM-010 Confirm Restore Deals from Bin'

    lead_ids = fields.Many2many(
        'crm.lead',
        'sgt_crm_bin_restore_confirm_rel',
        'wizard_id',
        'lead_id',
        string='Deals',
        readonly=True,
    )
    deal_count = fields.Integer(string='Deals to Restore', compute='_compute_deal_count')

    @api.depends('lead_ids')
    def _compute_deal_count(self):
        for rec in self:
            rec.deal_count = len(rec.lead_ids)

    def action_confirm_restore(self):
        self.ensure_one()
        return self.lead_ids.action_restore_from_bin()
