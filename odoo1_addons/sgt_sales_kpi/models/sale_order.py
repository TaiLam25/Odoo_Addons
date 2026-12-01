# -*- coding: utf-8 -*-
from odoo import models, fields, api


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _sync_sales_kpi(self):
        """Cập nhật tự động KPI Sales khi đơn hàng thay đổi trạng thái hoặc doanh số"""
        Kpi = self.env['sgt.sales.kpi'].sudo()
        for order in self:
            if not order.user_id or not order.date_order:
                continue
            order_date = order.date_order.date()
            kpis = Kpi.search([
                ('user_id', '=', order.user_id.id),
                ('company_id', '=', order.company_id.id),
                ('date_from', '<=', order_date),
                ('date_to', '>=', order_date),
            ])
            if kpis:
                kpis._compute_sales_actual()
                kpis._compute_forecast_and_ranking()

    def action_confirm(self):
        res = super().action_confirm()
        self._sync_sales_kpi()
        return res

    def action_cancel(self):
        res = super().action_cancel()
        self._sync_sales_kpi()
        return res

    def action_draft(self):
        res = super().action_draft()
        self._sync_sales_kpi()
        return res

    def write(self, vals):
        res = super().write(vals)
        if any(f in vals for f in ['user_id', 'date_order', 'amount_untaxed', 'state', 'company_id']):
            self._sync_sales_kpi()
        return res

    def unlink(self):
        orders_data = [
            (o.user_id.id, o.date_order, o.company_id.id)
            for o in self if o.user_id and o.date_order
        ]
        res = super().unlink()
        Kpi = self.env['sgt.sales.kpi'].sudo()
        for user_id, date_order, company_id in orders_data:
            order_date = date_order.date()
            kpis = Kpi.search([
                ('user_id', '=', user_id),
                ('company_id', '=', company_id),
                ('date_from', '<=', order_date),
                ('date_to', '>=', order_date),
            ])
            if kpis:
                kpis._compute_sales_actual()
                kpis._compute_forecast_and_ranking()
        return res
