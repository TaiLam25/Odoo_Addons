import base64
import csv
from datetime import timedelta
import io
import logging

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)

BIN_DAYS = 14
BIN_ARCHIVE_DAYS = 90
BIN_PURGE_DAYS = 180


class CrmBinPurgeLog(models.Model):
    _name = 'sgt.crm.bin.purge.log'
    _description = 'CRM-010 Bin Purge Snapshot Log'
    _order = 'purged_at desc, id desc'

    name = fields.Char(string='Snapshot Name', required=True, readonly=True)
    purged_at = fields.Datetime(string='Purged At', required=True, readonly=True)
    deal_count = fields.Integer(string='Purged Deals', readonly=True)
    csv_file = fields.Binary(string='CSV Snapshot', attachment=True, readonly=True)
    csv_filename = fields.Char(string='CSV Filename', readonly=True)
    note = fields.Char(string='Note', readonly=True)


class CrmBinQueue(models.Model):
    _name = 'sgt.crm.bin.queue'
    _description = 'CRM-010 Bin Queue'
    _order = 'queued_at desc, id desc'

    lead_id = fields.Many2one('crm.lead', string='Deal', required=True, ondelete='cascade', index=True)
    user_id = fields.Many2one(related='lead_id.user_id', string='Salesperson', readonly=True)
    source_funnel_name = fields.Char(string='Source Funnel', readonly=True)
    source_stage_name = fields.Char(string='Source Stage', readonly=True)
    stage_since = fields.Datetime(string='Stage Since', readonly=True)
    days_in_stage = fields.Integer(string='Days in Stage', readonly=True)
    state = fields.Selection([
        ('pending', 'Pending'),
        ('moved', 'Moved to Bin'),
        ('archived', 'Archived (Tier 1)'),
        ('restored', 'Restored'),
        ('skipped', 'Skipped'),
    ], default='pending', string='Status', index=True, readonly=True)
    queued_at = fields.Datetime(default=fields.Datetime.now, string='Queued At', readonly=True)
    processed_at = fields.Datetime(string='Processed At', readonly=True)
    note = fields.Char(string='Note', readonly=True)

    @api.model
    def _describe_lead_location(self, lead):
        if lead.sgt_crm002_sale_funnel_id:
            return lead.sgt_crm002_sale_funnel_id.name, (lead.sgt_crm002_sale_stage_id.name or '')
        if lead.sgt_crm002_funnel_id and lead.sgt_crm002_step in ('data', 'verified'):
            funnel_name = lead.sgt_crm002_funnel_id.name
            stage = self.env['sgt.crm002.funnel.stage'].sudo().search([
                ('funnel_id', '=', lead.sgt_crm002_funnel_id.id),
                ('step_key', '=', lead.sgt_crm002_step),
            ], limit=1)
            stage_name = stage.name if stage else (lead.sgt_crm002_step or '')
            return funnel_name, stage_name
        return 'Match Making', (lead.stage_id.name or '')

    @api.model
    def _enqueue_expired_deals(self, now=None):
        now = now or fields.Datetime.now()
        bin_days = self._get_retention_days('sgt_crm_bin.bin_days', BIN_DAYS)
        if bin_days <= 0:
            return 0
        cutoff = now - timedelta(days=bin_days)
        domain = [
            ('active', '=', True),
            ('probability', '<', 100),
            ('won_status', 'not in', ('won', 'lost')),
            ('sgt_in_trash', '=', False),
            '|', ('sgt_crm002_stage_since', '<=', cutoff),
            '&', ('sgt_crm002_stage_since', '=', False),
            '|', ('date_last_stage_update', '<=', cutoff),
            '&', ('date_last_stage_update', '=', False), ('create_date', '<=', cutoff),
        ]
        leads = self.env['crm.lead'].sudo().search(domain)
        if not leads:
            return 0
        existing_pending = set(
            self.sudo().search([('lead_id', 'in', leads.ids), ('state', '=', 'pending')]).mapped('lead_id').ids
        )
        created = 0
        for lead in leads:
            if lead.id in existing_pending:
                continue
            since = lead._sgt_crm002_since()
            if not since or since > cutoff:
                continue
            days = max(bin_days, int((now - since).total_seconds() // 86400))
            funnel_name, stage_name = self._describe_lead_location(lead)
            self.sudo().create({
                'lead_id': lead.id,
                'source_funnel_name': funnel_name,
                'source_stage_name': stage_name,
                'stage_since': since,
                'days_in_stage': days,
                'state': 'pending',
                'queued_at': now,
            })
            created += 1
        return created

    @api.model
    def _process_pending_queue(self, now=None, batch_size=200):
        now = now or fields.Datetime.now()
        bin_days = self._get_retention_days('sgt_crm_bin.bin_days', BIN_DAYS)
        if bin_days <= 0:
            return 0
        cutoff = now - timedelta(days=bin_days)
        pending = self.sudo().search([('state', '=', 'pending')], order='queued_at asc, id asc', limit=batch_size)
        moved = 0
        for item in pending:
            lead = item.lead_id
            since = lead._sgt_crm002_since() if lead.exists() else False
            eligible = (
                lead.exists()
                and lead.active
                and not lead.sgt_in_trash
                and lead.won_status not in ('won', 'lost')
                and lead.probability < 100
                and since
                and since <= cutoff
            )
            if not eligible:
                item.write({
                    'state': 'skipped',
                    'processed_at': now,
                    'note': 'Deal status or stage changed before processing.',
                })
                continue
            days = max(bin_days, int((now - since).total_seconds() // 86400))
            lead._sgt_move_to_bin(
                reason=_('Exceeded %s days (%s days) without stage change.') % (bin_days, days),
            )
            item.write({
                'state': 'moved',
                'processed_at': now,
                'days_in_stage': days,
                'note': _('Moved to Bin.'),
            })
            moved += 1
        return moved

    @api.model
    def _get_retention_days(self, param_key, default_days):
        raw = self.env['ir.config_parameter'].sudo().get_param(param_key)
        if not raw:
            return default_days
        try:
            return int(raw)
        except (TypeError, ValueError):
            return default_days

    @api.model
    def _archive_expired_bin_deals(self, now=None, batch_size=200):
        now = now or fields.Datetime.now()
        archive_days = self._get_retention_days('sgt_crm_bin.archive_days', BIN_ARCHIVE_DAYS)
        if archive_days <= 0:
            return 0
        cutoff = now - timedelta(days=archive_days)
        leads = self.env['crm.lead'].sudo().search([
            ('active', '=', True),
            ('sgt_in_trash', '=', True),
            ('sgt_trash_entered_at', '!=', False),
            ('sgt_trash_entered_at', '<=', cutoff),
        ], order='sgt_trash_entered_at asc, id asc', limit=batch_size)
        if not leads:
            return 0
        archived = 0
        for lead in leads:
            lead._sgt_crm002_internal_update({
                'active': False,
                'sgt_trash_archived_at': now,
            })
            self.sudo().search([
                ('lead_id', '=', lead.id),
                ('state', 'in', ('pending', 'moved')),
            ]).write({
                'state': 'archived',
                'processed_at': now,
                'note': _('Auto-archived after %s days in Bin.') % archive_days,
            })
            lead.sudo().message_post(
                body=_('Auto-archived from Bin after %s days (Tier 1 cleanup).') % archive_days,
                subtype_xmlid='mail.mt_note',
            )
            archived += 1
        return archived

    @api.model
    def _build_purge_csv(self, leads, purged_at):
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            'Lead ID', 'Deal Name', 'Company', 'Contact Name', 'Phone', 'Email',
            'Source Funnel', 'CRM Stage', 'Data Stage', 'Sale Stage',
            'Expected Revenue', 'Salesperson', 'Moved to Bin At', 'Archived At', 'Purged At',
        ])
        purged_str = fields.Datetime.to_string(purged_at)
        for lead in leads:
            writer.writerow([
                lead.id,
                lead.name or '',
                lead.partner_name or '',
                lead.contact_name or '',
                lead.phone or '',
                lead.email_from or '',
                lead.sgt_trash_source_funnel_id.name or '',
                lead.stage_id.name or '',
                lead.sgt_crm002_step or '',
                lead.sgt_crm002_sale_stage_id.name or '',
                lead.expected_revenue or 0.0,
                lead.user_id.name or '',
                fields.Datetime.to_string(lead.sgt_trash_entered_at) if lead.sgt_trash_entered_at else '',
                fields.Datetime.to_string(lead.sgt_trash_archived_at) if lead.sgt_trash_archived_at else '',
                purged_str,
            ])
        return buf.getvalue().encode('utf-8-sig')

    @api.model
    def _purge_expired_archived_deals(self, now=None, batch_size=200):
        now = now or fields.Datetime.now()
        purge_days = self._get_retention_days('sgt_crm_bin.purge_days', BIN_PURGE_DAYS)
        if purge_days <= 0:
            return 0
        cutoff = now - timedelta(days=purge_days)
        leads = self.env['crm.lead'].sudo().with_context(active_test=False).search([
            ('active', '=', False),
            ('sgt_in_trash', '=', True),
            ('sgt_trash_archived_at', '!=', False),
            ('sgt_trash_archived_at', '<=', cutoff),
        ], order='sgt_trash_archived_at asc, id asc', limit=batch_size)
        if not leads:
            return 0
        csv_bytes = self._build_purge_csv(leads, now)
        stamp = now.strftime('%Y%m%d_%H%M%S')
        count = len(leads)
        self.env['sgt.crm.bin.purge.log'].sudo().create({
            'name': _('Bin Purge %s (%s deals)') % (now.strftime('%Y-%m-%d %H:%M'), count),
            'purged_at': now,
            'deal_count': count,
            'csv_file': base64.b64encode(csv_bytes),
            'csv_filename': f'sgt_bin_purge_{stamp}.csv',
            'note': _('Exported CSV snapshot and purged %s deal(s) archived >= %s days.') % (count, purge_days),
        })
        leads.sudo().with_context(sgt_bin_purge=True).unlink()
        return count

    @api.model
    def _cron_process_bin_queue(self):
        now = fields.Datetime.now()
        enqueued = self._enqueue_expired_deals(now=now)
        moved = self._process_pending_queue(now=now)
        archived = self._archive_expired_bin_deals(now=now)
        purged = self._purge_expired_archived_deals(now=now)
        _logger.info(
            'CRM-010 Bin Queue: enqueued=%s, moved=%s, archived=%s, purged=%s',
            enqueued, moved, archived, purged,
        )
        return {'enqueued': enqueued, 'moved': moved, 'archived': archived, 'purged': purged}

    def action_run_queue_now(self):
        self.env['sgt.crm002.service']._check_admin()
        res = self.env['sgt.crm.bin.queue']._cron_process_bin_queue()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Bin Queue Processed'),
                'message': _(
                    'Enqueued: %s, Moved to Bin: %s, Archived (Tier 1): %s, Purged (Tier 2): %s'
                ) % (res['enqueued'], res['moved'], res['archived'], res['purged']),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    sgt_bin_days = fields.Integer(
        string='Days Before Moving to Bin',
        config_parameter='sgt_crm_bin.bin_days',
        default=BIN_DAYS,
    )
    sgt_bin_archive_days = fields.Integer(
        string='Tier 1: Archive After (Days in Bin)',
        config_parameter='sgt_crm_bin.archive_days',
        default=BIN_ARCHIVE_DAYS,
    )
    sgt_bin_purge_days = fields.Integer(
        string='Tier 2: CSV Snapshot & Purge After (Days Archived)',
        config_parameter='sgt_crm_bin.purge_days',
        default=BIN_PURGE_DAYS,
    )
