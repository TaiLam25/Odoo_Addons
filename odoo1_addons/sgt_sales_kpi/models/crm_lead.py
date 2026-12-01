# -*- coding: utf-8 -*-
from odoo import models, fields, api


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    def _sync_crm_kpi(self):
        """Cập nhật tự động KPI Sales khi cơ hội CRM thay đổi giai đoạn hoặc doanh thu"""
        Kpi = self.env['sgt.sales.kpi'].sudo()
        for lead in self:
            if not lead.user_id:
                continue
            lead_dt = lead.date_closed or lead.date_deadline or lead.create_date
            if not lead_dt:
                continue
            lead_date = lead_dt.date() if isinstance(lead_dt, fields.Datetime) or hasattr(lead_dt, 'date') else lead_dt
            domain = [
                ('user_id', '=', lead.user_id.id),
                ('kpi_source', '=', 'crm'),
                ('date_from', '<=', lead_date),
                ('date_to', '>=', lead_date),
            ]
            if lead.company_id:
                domain.append(('company_id', '=', lead.company_id.id))
            kpis = Kpi.search(domain)
            if kpis:
                kpis._compute_sales_actual()
                kpis._compute_forecast_and_ranking()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sync_crm_kpi()
        return records

    def action_set_won(self):
        res = super().action_set_won()
        self._sync_crm_kpi()
        return res

    def action_set_lost(self, **kwargs):
        res = super().action_set_lost(**kwargs)
        self._sync_crm_kpi()
        return res

    def write(self, vals):
        old_info = []
        if any(f in vals for f in ['user_id', 'stage_id', 'date_closed', 'expected_revenue', 'company_id', 'active']):
            for lead in self:
                old_info.append((
                    lead.user_id.id,
                    lead.company_id.id if lead.company_id else False,
                    lead.date_closed or lead.date_deadline or lead.create_date
                ))

        res = super().write(vals)

        if old_info:
            self._sync_crm_kpi()
            Kpi = self.env['sgt.sales.kpi'].sudo()
            for old_user_id, old_company_id, old_dt in old_info:
                if old_user_id and old_dt:
                    old_date = old_dt.date() if hasattr(old_dt, 'date') else old_dt
                    domain = [
                        ('user_id', '=', old_user_id),
                        ('kpi_source', '=', 'crm'),
                        ('date_from', '<=', old_date),
                        ('date_to', '>=', old_date),
                    ]
                    if old_company_id:
                        domain.append(('company_id', '=', old_company_id))
                    kpis = Kpi.search(domain)
                    if kpis:
                        kpis._compute_sales_actual()
                        kpis._compute_forecast_and_ranking()
        return res

    def unlink(self):
        leads_data = [
            (
                l.user_id.id,
                l.company_id.id if l.company_id else False,
                l.date_closed or l.date_deadline or l.create_date
            )
            for l in self if l.user_id
        ]
        res = super().unlink()
        Kpi = self.env['sgt.sales.kpi'].sudo()
        for user_id, comp_id, dt in leads_data:
            if user_id and dt:
                d = dt.date() if hasattr(dt, 'date') else dt
                domain = [
                    ('user_id', '=', user_id),
                    ('kpi_source', '=', 'crm'),
                    ('date_from', '<=', d),
                    ('date_to', '>=', d),
                ]
                if comp_id:
                    domain.append(('company_id', '=', comp_id))
                kpis = Kpi.search(domain)
                if kpis:
                    kpis._compute_sales_actual()
                    kpis._compute_forecast_and_ranking()
        return res
