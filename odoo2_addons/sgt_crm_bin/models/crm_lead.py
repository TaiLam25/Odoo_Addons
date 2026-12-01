from markupsafe import escape
from odoo import _, fields, models
from odoo.exceptions import AccessError


class CrmLeadBin(models.Model):
    _inherit = 'crm.lead'

    sgt_in_trash = fields.Boolean(
        string='In Bin', default=False, copy=False, index=True)
    sgt_trash_entered_at = fields.Datetime(
        string='Moved to Bin At', copy=False, readonly=True)
    sgt_trash_source_funnel_id = fields.Many2one(
        'sgt.crm002.funnel', string='Bin Source Funnel', copy=False,
        index=True, ondelete='set null')
    sgt_trash_archived_at = fields.Datetime(
        string='Bin Archived At', copy=False, readonly=True, index=True)

    def _sgt_resolve_source_funnel(self):
        self.ensure_one()
        if self.sgt_crm002_sale_funnel_id:
            return self.sgt_crm002_sale_funnel_id
        if self.sgt_crm002_funnel_id and self.sgt_crm002_step in ('data', 'verified'):
            return self.sgt_crm002_funnel_id
        mm = self.env['sgt.crm002.funnel'].sudo().search(
            [('code', '=', 'mm'), ('active', '=', True)], limit=1)
        if mm:
            return mm
        return self.sgt_crm002_funnel_id

    def _sgt_move_to_bin(self, reason=''):
        now = fields.Datetime.now()
        Progress = self.env['sgt.crm002.progress'].sudo()
        for lead in self:
            if lead.sgt_in_trash:
                continue
            source_funnel = lead._sgt_resolve_source_funnel()
            lead._sgt_crm002_internal_update({
                'sgt_in_trash': True,
                'sgt_trash_entered_at': now,
                'sgt_trash_source_funnel_id': source_funnel.id if source_funnel else False,
            })
            Progress.search([
                ('lead_id', '=', lead.id), ('intake_active', '=', True)
            ]).write({'intake_active': False})
            funnel_label = source_funnel.name if source_funnel else 'CRM'
            msg = _('Moved deal to Bin (%s).') % escape(funnel_label)
            if reason:
                msg = f'{msg} {escape(reason)}'
            lead.sudo().message_post(body=msg, subtype_xmlid='mail.mt_note')

    def _check_bin_restore_access(self):
        user = self.env.user
        is_manager = (
            user.has_group('base.group_system')
            or user.has_group('sales_team.group_sale_manager')
            or user.has_group('sales_team.group_sale_salesman_all_leads')
        )
        if is_manager:
            return
        if not user.has_group('sales_team.group_sale_salesman'):
            raise AccessError(_('You do not have permission to restore deals from Bin.'))
        restore_rec = self.env['sgt.crm002.funnel'].sudo().search(
            [('code', '=', 'bin_restore'), ('active', '=', True)], limit=1)
        svc = self.env['sgt.crm002.service']
        if restore_rec and not svc._allowed(restore_rec):
            raise AccessError(_('Your department is not allowed to use Restore. Contact an Administrator.'))
        allowed_funnel_ids = set(svc._visible_funnels().ids)
        forbidden = self.filtered(lambda l: l.sgt_trash_source_funnel_id and l.sgt_trash_source_funnel_id.id not in allowed_funnel_ids)
        if forbidden:
            raise AccessError(_('You do not have permission to restore deals from that funnel.'))
        others = self.filtered(lambda l: l.user_id.id != user.id)
        if others:
            raise AccessError(_('You can only restore deals assigned to you. Contact an Administrator to restore other deals.'))

    def action_open_restore_confirm_wizard(self):
        bin_leads = self.filtered('sgt_in_trash')
        if not bin_leads:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Deals in Bin'),
                    'message': _('None of the selected deals are currently in Bin.'),
                    'type': 'warning',
                    'sticky': False,
                },
            }
        bin_leads._check_bin_restore_access()
        wizard = self.env['sgt.crm.bin.restore.confirm.wizard'].create({
            'lead_ids': [(6, 0, bin_leads.ids)],
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Confirm Restore'),
            'res_model': 'sgt.crm.bin.restore.confirm.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'view_id': self.env.ref('sgt_crm_bin.view_crm_bin_restore_confirm_wizard_form').id,
            'target': 'new',
        }

    def action_restore_from_bin(self):
        bin_leads = self.filtered('sgt_in_trash')
        if not bin_leads:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Deals in Bin'),
                    'message': _('None of the selected deals are currently in Bin.'),
                    'type': 'warning',
                    'sticky': False,
                },
            }

        bin_leads._check_bin_restore_access()
        now = fields.Datetime.now()
        Progress = self.env['sgt.crm002.progress'].sudo()
        Queue = self.env['sgt.crm.bin.queue'].sudo()
        for lead in bin_leads:
            lead._sgt_crm002_internal_update({
                'active': True,
                'sgt_in_trash': False,
                'sgt_trash_entered_at': False,
                'sgt_trash_archived_at': False,
                'sgt_trash_source_funnel_id': False,
                'sgt_crm002_stage_since': now,
            })
            if lead.sgt_crm002_funnel_id and lead.sgt_crm002_step in ('data', 'verified'):
                Progress.search([
                    ('lead_id', '=', lead.id),
                    ('funnel_id', '=', lead.sgt_crm002_funnel_id.id),
                ]).write({'intake_active': True, 'stage_key': lead.sgt_crm002_step})
            Queue.search([
                ('lead_id', '=', lead.id),
                ('state', 'in', ('pending', 'moved', 'archived')),
            ]).write({'state': 'restored', 'processed_at': now})
            lead.sudo().message_post(
                body=_('Restored deal from Bin.'),
                subtype_xmlid='mail.mt_note',
            )
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Deals Restored'),
                'message': _('Restored %s deal(s) to their original funnel and stage.') % len(bin_leads),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_archive_from_bin(self):
        user = self.env.user
        if not (user.has_group('base.group_system') or user.has_group('sales_team.group_sale_manager')):
            raise AccessError(_('Only Administrators or Sales Managers can archive deals in Bin.'))
        targets = self.filtered(lambda l: l.sgt_in_trash and l.active)
        if not targets:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Deals to Archive'),
                    'message': _('None of the selected deals are active in Bin.'),
                    'type': 'warning',
                    'sticky': False,
                },
            }
        now = fields.Datetime.now()
        Queue = self.env['sgt.crm.bin.queue'].sudo()
        for lead in targets:
            lead._sgt_crm002_internal_update({
                'active': False,
                'sgt_trash_archived_at': now,
            })
            Queue.search([
                ('lead_id', '=', lead.id),
                ('state', 'in', ('pending', 'moved')),
            ]).write({
                'state': 'archived',
                'processed_at': now,
                'note': _('Archived manually from Bin.'),
            })
            lead.sudo().message_post(
                body=_('Archived deal from Bin (Tier 1 cleanup).'),
                subtype_xmlid='mail.mt_note',
            )
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Deals Archived'),
                'message': _('Archived %s deal(s) from Bin.') % len(targets),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def unlink(self):
        if not self.env.su and not self.env.context.get('sgt_bin_purge'):
            user = self.env.user
            is_manager = (
                user.has_group('base.group_system')
                or user.has_group('sales_team.group_sale_manager')
            )
            if not is_manager and self.filtered('sgt_in_trash'):
                raise AccessError(_('Only Administrators or Sales Managers can permanently delete deals in Bin.'))
        return super().unlink()
