# -*- coding: utf-8 -*-
from odoo import models, fields, api, _


class AccountMove(models.Model):
    _inherit = 'account.move'

    commission_ids = fields.One2many('sgt.commission', 'invoice_id', string='Hoa hồng Sales')
    commission_count = fields.Integer(string='Số khoản hoa hồng', compute='_compute_commission_summary')
    commission_total = fields.Monetary(string='Tổng hoa hồng', compute='_compute_commission_summary')

    @api.depends('commission_ids', 'commission_ids.commission_amount', 'commission_ids.state')
    def _compute_commission_summary(self):
        for move in self:
            active_comms = move.commission_ids.filtered(lambda c: c.state != 'cancelled')
            move.commission_count = len(active_comms)
            move.commission_total = sum(active_comms.mapped('commission_amount'))

    def write(self, vals):
        res = super().write(vals)
        # Tự động quét và tính hoa hồng khi hóa đơn được thanh toán (hoàn tất hoặc từng phần)
        if 'payment_state' in vals or 'state' in vals:
            for move in self:
                if move.state == 'posted':
                    if move.move_type == 'out_invoice':
                        move._generate_invoice_commissions()
                    elif move.move_type == 'out_refund':
                        move._generate_refund_commissions()
        return res

    def _generate_invoice_commissions(self):
        """
        Tự động tính hoa hồng cho Hóa đơn khách hàng theo thanh toán thực thu:
        - Hỗ trợ thanh toán toàn bộ (payment_state = 'paid' hoặc 'in_payment')
        - Hỗ trợ thanh toán từng phần (payment_state = 'partial')
        - Chống tính trùng: Chỉ tính trên phần tiền mới thực thu lũy kế chưa tính hoa hồng.
        """
        self.ensure_one()
        if self.move_type != 'out_invoice' or self.state != 'posted':
            return

        if self.payment_state not in ('paid', 'in_payment', 'partial'):
            return

        # Xác định nhân viên kinh doanh hưởng hoa hồng
        salesman = self.invoice_user_id
        order = False
        if not salesman and hasattr(self, 'invoice_line_ids'):
            for line in self.invoice_line_ids:
                if line.sale_line_ids:
                    order = line.sale_line_ids[0].order_id
                    salesman = order.user_id
                    break

        if not salesman:
            return

        Rule = self.env['sgt.commission.rule'].sudo()
        Commission = self.env['sgt.commission'].sudo()

        rule = Rule.find_applicable_rule(
            trigger_source='invoice_paid',
            user=salesman,
            team=self.team_id or (order.team_id if order else False),
            date=self.invoice_date or fields.Date.context_today(self)
        )
        if not rule:
            return

        total_base = self.amount_untaxed if rule.calculation_basis == 'untaxed' else self.amount_total
        if total_base <= 0.0 or self.amount_total < rule.min_amount:
            return

        # Tính tỷ lệ tiền thực thu lũy kế của hóa đơn
        paid_amount = max(0.0, self.amount_total - self.amount_residual)
        if paid_amount <= 0.0:
            return

        paid_ratio = min(1.0, paid_amount / self.amount_total) if self.amount_total > 0 else 1.0
        current_eligible_base = self.currency_id.round(total_base * paid_ratio)

        # Lấy doanh thu căn cứ đã tính hoa hồng trong các đợt trước
        existing_comms = Commission.search([
            ('invoice_id', '=', self.id),
            ('rule_id', '=', rule.id),
            ('state', '!=', 'cancelled')
        ])
        already_commissioned_base = sum(existing_comms.mapped('commission_base_amount'))

        # Phần doanh thu mới phát sinh của đợt thanh toán này
        installment_base = self.currency_id.round(current_eligible_base - already_commissioned_base)
        if installment_base <= 0.01:
            return

        comm_amount, applied_rate = rule.compute_commission_amount(installment_base)
        if comm_amount <= 0.0:
            return

        unique_code = f"COMM_INV_{self.id}_RULE_{rule.id}_CUMUL_{round(current_eligible_base, 2)}"
        if Commission.search([('unique_code', '=', unique_code)], limit=1):
            return

        is_partial = self.payment_state == 'partial'
        ratio_step = installment_base / total_base if total_base > 0 else 1.0

        Commission.create({
            'user_id': salesman.id,
            'team_id': self.team_id.id if self.team_id else (order.team_id.id if order else False),
            'rule_id': rule.id,
            'trigger_source': 'invoice_paid',
            'invoice_id': self.id,
            'order_id': order.id if order else False,
            'currency_id': self.currency_id.id,
            'source_amount': total_base,
            'partial_payment_ratio': round(ratio_step, 4),
            'commission_base_amount': installment_base,
            'rate': applied_rate,
            'commission_amount': comm_amount,
            'date': fields.Date.context_today(self),
            'state': 'draft',
            'unique_code': unique_code,
            'note': _('Hoa hồng thanh toán từng phần (Đợt %.1f%%, lũy kế đã thanh toán %.1f%% trên hóa đơn %s)') % (
                ratio_step * 100.0, paid_ratio * 100.0, self.name
            ) if is_partial else _('Hoa hồng thanh toán hoàn tất 100%% trên hóa đơn %s') % self.name,
        })

    def _generate_refund_commissions(self):
        """Xử lý trường hợp Hóa đơn điều chỉnh / Hoàn tiền (Credit Note)."""
        self.ensure_one()
        if self.move_type != 'out_refund' or self.state != 'posted':
            return

        Commission = self.env['sgt.commission'].sudo()
        orig_invoice = self.reversed_entry_id
        if not orig_invoice:
            return

        # Tìm các khoản hoa hồng của hóa đơn gốc để tính điều chỉnh giảm
        orig_comms = Commission.search([
            ('invoice_id', '=', orig_invoice.id),
            ('state', 'in', ('approved', 'paid'))
        ])
        if not orig_comms:
            return

        refund_ratio = min(1.0, self.amount_total / orig_invoice.amount_total) if orig_invoice.amount_total > 0 else 1.0
        for comm in orig_comms:
            adj_code = f"COMM_REFUND_{self.id}_ORIG_{comm.id}"
            if Commission.search([('unique_code', '=', adj_code)], limit=1):
                continue

            refund_comm_amount = self.currency_id.round(comm.commission_amount * refund_ratio)
            if refund_comm_amount <= 0.0:
                continue

            Commission.create({
                'user_id': comm.user_id.id,
                'team_id': comm.team_id.id if comm.team_id else False,
                'rule_id': comm.rule_id.id if comm.rule_id else False,
                'trigger_source': 'adjustment',
                'invoice_id': self.id,
                'order_id': comm.order_id.id if comm.order_id else False,
                'currency_id': comm.currency_id.id,
                'source_amount': -abs(self.amount_total),
                'partial_payment_ratio': refund_ratio,
                'commission_base_amount': -abs(comm.commission_base_amount * refund_ratio),
                'rate': comm.rate,
                'commission_amount': -abs(refund_comm_amount),
                'date': fields.Date.context_today(self),
                'state': 'draft',
                'unique_code': adj_code,
                'note': _('Điều chỉnh giảm hoa hồng do Hóa đơn hoàn tiền %s cho Hóa đơn gốc %s (Khoản gốc %s)') % (
                    self.name, orig_invoice.name, comm.name
                ),
            })

    def action_view_commissions(self):
        """Smart button mở danh sách hoa hồng liên kết với hóa đơn."""
        self.ensure_one()
        return {
            'name': _('Hoa hồng Hóa đơn %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'sgt.commission',
            'view_mode': 'list,form',
            'domain': [('invoice_id', '=', self.id)],
            'context': {
                'default_invoice_id': self.id,
                'default_user_id': self.invoice_user_id.id if self.invoice_user_id else False,
            },
        }
