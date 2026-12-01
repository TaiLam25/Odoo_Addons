# -*- coding: utf-8 -*-
from odoo import models, fields, api, _


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    commission_ids = fields.One2many('sgt.commission', 'order_id', string='Hoa hồng Sales')
    commission_count = fields.Integer(string='Số khoản hoa hồng', compute='_compute_commission_summary')
    commission_total = fields.Monetary(string='Tổng hoa hồng', compute='_compute_commission_summary')

    @api.depends('commission_ids', 'commission_ids.commission_amount', 'commission_ids.state')
    def _compute_commission_summary(self):
        for order in self:
            active_comms = order.commission_ids.filtered(lambda c: c.state != 'cancelled')
            order.commission_count = len(active_comms)
            order.commission_total = sum(active_comms.mapped('commission_amount'))

    def action_confirm(self):
        res = super().action_confirm()
        for order in self:
            order._generate_sale_order_commissions()
        return res

    def _generate_sale_order_commissions(self):
        """Tự động tính hoa hồng khi Đơn bán hàng được xác nhận."""
        self.ensure_one()
        if not self.user_id:
            return

        Rule = self.env['sgt.commission.rule'].sudo()
        Commission = self.env['sgt.commission'].sudo()

        rule = Rule.find_applicable_rule(
            trigger_source='sale_confirmed',
            user=self.user_id,
            team=self.team_id,
            date=fields.Date.context_today(self)
        )
        if not rule:
            return

        base_amount = self.amount_untaxed if rule.calculation_basis == 'untaxed' else self.amount_total
        if base_amount <= 0.0 or base_amount < rule.min_amount:
            return

        unique_code = f"COMM_SO_{self.id}_RULE_{rule.id}"
        existing = Commission.search([('unique_code', '=', unique_code)], limit=1)
        if existing:
            return

        comm_amount, applied_rate = rule.compute_commission_amount(base_amount)
        if comm_amount <= 0.0:
            return

        Commission.create({
            'user_id': self.user_id.id,
            'team_id': self.team_id.id if self.team_id else False,
            'rule_id': rule.id,
            'trigger_source': 'sale_confirmed',
            'order_id': self.id,
            'currency_id': self.currency_id.id,
            'source_amount': base_amount,
            'partial_payment_ratio': 1.0,
            'commission_base_amount': base_amount,
            'rate': applied_rate,
            'commission_amount': comm_amount,
            'date': fields.Date.context_today(self),
            'state': 'draft',
            'unique_code': unique_code,
            'note': _('Tự động ghi nhận khi xác nhận Đơn bán hàng %s') % self.name,
        })

    def action_cancel(self):
        res = super().action_cancel()
        Commission = self.env['sgt.commission'].sudo()
        for order in self:
            for comm in order.commission_ids:
                if comm.state == 'draft':
                    comm.write({'state': 'cancelled', 'note': _('Tự động hủy do Đơn hàng %s bị hủy') % order.name})
                elif comm.state in ('approved', 'paid'):
                    # Tạo bản ghi điều chỉnh giảm (Clawback Audit)
                    adj_code = f"COMM_ADJ_SO_{order.id}_COMM_{comm.id}"
                    existing_adj = Commission.search([('unique_code', '=', adj_code)], limit=1)
                    if not existing_adj:
                        Commission.create({
                            'user_id': comm.user_id.id,
                            'team_id': comm.team_id.id if comm.team_id else False,
                            'rule_id': comm.rule_id.id if comm.rule_id else False,
                            'trigger_source': 'adjustment',
                            'order_id': order.id,
                            'currency_id': comm.currency_id.id,
                            'source_amount': comm.source_amount,
                            'partial_payment_ratio': comm.partial_payment_ratio,
                            'commission_base_amount': comm.commission_base_amount,
                            'rate': comm.rate,
                            'commission_amount': -abs(comm.commission_amount),
                            'date': fields.Date.context_today(order),
                            'state': 'draft',
                            'unique_code': adj_code,
                            'note': _('Điều chỉnh giảm hoa hồng do Đơn hàng %s bị hủy sau khi đã duyệt/thanh toán (Khoản gốc %s)') % (order.name, comm.name),
                        })
        return res

    def action_view_commissions(self):
        """Smart button mở danh sách hoa hồng liên kết với đơn bán hàng."""
        self.ensure_one()
        return {
            'name': _('Hoa hồng Đơn hàng %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'sgt.commission',
            'view_mode': 'list,form',
            'domain': [('order_id', '=', self.id)],
            'context': {
                'default_order_id': self.id,
                'default_user_id': self.user_id.id if self.user_id else False,
            },
        }
