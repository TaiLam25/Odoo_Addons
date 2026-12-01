from odoo import _, api, models
from odoo.exceptions import AccessError

from odoo.addons.sgt_crm_campaign.models.service import SIDEBAR_ORDER, VIEW_MODES


class Crm002ServiceBin(models.AbstractModel):
    _inherit = 'sgt.crm002.service'

    def _visible_funnels(self):
        return super()._visible_funnels().filtered(lambda f: f.group_key != 'bin_restore')

    def _funnel_count_domain(self, funnel):
        return super()._funnel_count_domain(funnel) + [('sgt_in_trash', '=', False)]

    def _bin_count_domain(self, funnel):
        domain = [('sgt_in_trash', '=', True), ('sgt_trash_source_funnel_id', '=', funnel.id)]
        if funnel.is_main or funnel.group_key == 'mm':
            domain.append(('type', '=', 'opportunity'))
        elif funnel.group_key == 'data':
            domain.append(('sgt_crm002_step', 'in', ['data', 'verified', 'potential']))
        return domain

    def _bin_counts(self, funnels):
        lead = self.env['crm.lead']
        counts = {}
        for f in funnels:
            try:
                counts[f.code] = lead.search_count(self._bin_count_domain(f))
            except AccessError:
                counts[f.code] = 0
        return counts

    @api.model
    def bootstrap(self):
        res = super().bootstrap()
        admin = res.get('is_admin', False)
        funnels = self._visible_funnels().sorted(lambda f: (f.sequence, f.id))
        bin_counts = self._bin_counts(funnels)
        subgroups = []
        total_bin = 0
        for key, label in SIDEBAR_ORDER:
            members = funnels.filtered(lambda f, key=key: f.group_key == key)
            if members or admin:
                sub_total = sum(bin_counts.get(f.code, 0) for f in members)
                total_bin += sub_total
                subgroups.append({
                    'key': key,
                    'name': label,
                    'count': sub_total,
                    'funnels': self._list_funnel_data(members, bin_counts),
                })
        restore_rec = self.env['sgt.crm002.funnel'].sudo().search(
            [('code', '=', 'bin_restore'), ('active', '=', True)], limit=1)
        can_restore = self._allowed(restore_rec) if restore_rec else self._sees_all()

        if subgroups or can_restore or admin:
            res['bin_group'] = {
                'key': 'bin',
                'name': 'Bin',
                'count': total_bin,
                'can_restore': can_restore,
                'subgroups': subgroups,
            }
        else:
            res['bin_group'] = False
        return res

    @api.model
    def open_intake(self, code, department_id=False, user_id=False):
        res = super().open_intake(code, department_id=department_id, user_id=user_id)
        if isinstance(res, dict) and isinstance(res.get('domain'), list):
            res['domain'] = list(res['domain']) + [('sgt_in_trash', '=', False)]
        return res

    @api.model
    def open_bin_restore(self):
        restore_rec = self.env['sgt.crm002.funnel'].sudo().search(
            [('code', '=', 'bin_restore'), ('active', '=', True)], limit=1)
        if restore_rec and not self._allowed(restore_rec):
            raise AccessError(_('Your department is not allowed to use Restore. Contact an Administrator.'))
        if not self._sees_all() and not self._has_sales():
            raise AccessError(_('You do not have permission to restore deals from Bin.'))

        wizard = self.env['sgt.crm.bin.restore.wizard'].create({})
        action = self.env['ir.actions.actions']._for_xml_id('sgt_crm_bin.action_crm_bin_restore_wizard')
        action['res_id'] = wizard.id
        return action

    @api.model
    def open_bin_all(self, department_id=False, user_id=False):
        if not self._sees_all() and not self._has_sales():
            raise AccessError(_('You do not have permission to view Bin.'))
        if department_id or user_id:
            self._staff_domain(department_id, user_id)

        action = self.env['ir.actions.actions']._for_xml_id('sgt_crm_bin.action_crm_bin_all')
        if not self._sees_all():
            visible_ids = self._visible_funnels().ids
            action['domain'] = [('sgt_in_trash', '=', True), ('sgt_trash_source_funnel_id', 'in', visible_ids)]
        else:
            action['domain'] = [('sgt_in_trash', '=', True)]
        action['context'] = {
            'sgt_in_bin': True,
            'sgt_bin_all': True,
            'sgt_bin_funnel_code': False,
            'sgt_crm002_funnel_code': False,
            'crm002_department_id': department_id or False,
            'crm002_user_id': user_id or False,
            'create': False,
        }
        return action

    @api.model
    def open_bin(self, code, department_id=False, user_id=False):
        funnel = self._find_funnel(code)
        self._check_funnel(funnel)
        if department_id or user_id:
            self._staff_domain(department_id, user_id)

        base_ctx = {
            'sgt_bin_funnel_code': funnel.code,
            'sgt_in_bin': True,
            'sgt_crm002_funnel_code': False,
            'crm002_department_id': department_id or False,
            'crm002_user_id': user_id or False,
            'search_default_assigned_to_me': 0,
            'show_user_team_stages': 0,
        }
        domain = self._bin_count_domain(funnel)

        if funnel.is_main or funnel.group_key == 'mm':
            kanban_view = self.env.ref('crm.crm_case_kanban_view_leads', raise_if_not_found=False)
            views, group_ctx = self._funnel_views(
                kanban_view.id if kanban_view else False,
                'stage_id',
                'crm.crm_case_tree_view_oppor',
            )
            return {
                'type': 'ir.actions.act_window',
                'name': f'Bin - {funnel.name}',
                'res_model': 'crm.lead',
                'view_mode': VIEW_MODES,
                'views': views,
                'target': 'current',
                'domain': domain,
                'context': {
                    **group_ctx,
                    **base_ctx,
                    'sgt_crm002_funnel_group': 'mm',
                },
                'help': 'No deals in Bin for this funnel.',
            }

        if funnel.group_key == 'sale':
            view = self.env.ref('sgt_crm_campaign.view_crm002_sale_kanban')
            views, group_ctx = self._funnel_views(
                view.id, 'sgt_crm002_sale_stage_id', 'sgt_crm_campaign.view_crm002_sale_list')
            return {
                'type': 'ir.actions.act_window',
                'name': f'Bin - {funnel.name}',
                'res_model': 'crm.lead',
                'view_mode': VIEW_MODES,
                'views': views,
                'target': 'current',
                'domain': domain,
                'context': {
                    **group_ctx,
                    **base_ctx,
                    'sgt_crm002_funnel_group': 'sale',
                    'sgt_crm002_funnel_code': funnel.code,
                },
                'help': 'No deals in Bin for this funnel.',
            }

        view = self.env.ref('sgt_crm_campaign.view_crm002_intake_kanban')
        views, group_ctx = self._funnel_views(
            view.id, 'sgt_crm002_step', 'sgt_crm_campaign.view_crm002_intake_list')
        return {
            'type': 'ir.actions.act_window',
            'name': f'Bin - {funnel.name}',
            'res_model': 'crm.lead',
            'view_mode': VIEW_MODES,
            'views': views,
            'target': 'current',
            'domain': domain,
            'context': {
                **group_ctx,
                **base_ctx,
                'sgt_crm002_funnel_group': 'data',
                'sgt_crm002_funnel_code': funnel.code,
            },
            'help': 'No deals in Bin for this funnel.',
        }
