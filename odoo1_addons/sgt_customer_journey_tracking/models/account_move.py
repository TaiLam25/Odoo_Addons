# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    @api.model_create_multi
    def create(self, vals_list):
        moves = super().create(vals_list)
        if self.env.context.get('skip_journey_tracking'):
            return moves

        JourneyEvent = self.env['sgt.customer.journey.event'].sudo()
        for move in moves:
            if move.move_type == 'out_invoice' and move.partner_id:
                p_id = move.partner_id.id
                u_id = move.invoice_user_id.id or self.env.user.id
                sale_order = move.invoice_line_ids.mapped('sale_line_ids.order_id')
                order_id = sale_order[0].id if sale_order else False
                lead_id = sale_order[0].opportunity_id.id if sale_order and sale_order[0].opportunity_id else False

                JourneyEvent.log_event(
                    customer_id=p_id,
                    stage='invoice',
                    event_type='invoice_created',
                    record_model='account.move',
                    record_id=move.id,
                    dt=move.create_date,
                    user_id=u_id,
                    name=_("Khởi tạo Hóa đơn bán hàng: %s (%s)") % (move.name or 'Nháp', move.amount_total),
                    lead_id=lead_id,
                    order_id=order_id,
                )
        return moves

    def write(self, vals):
        if self.env.context.get('skip_journey_tracking'):
            return super().write(vals)

        JourneyEvent = self.env['sgt.customer.journey.event'].sudo()
        pre_data = {
            m.id: {
                'state': m.state,
                'payment_state': m.payment_state
            } for m in self
        }

        res = super().write(vals)

        for move in self:
            if move.move_type != 'out_invoice' or not move.partner_id:
                continue

            pre = pre_data.get(move.id)
            if not pre:
                continue

            p_id = move.partner_id.id
            u_id = move.invoice_user_id.id or self.env.user.id
            sale_order = move.invoice_line_ids.mapped('sale_line_ids.order_id')
            order_id = sale_order[0].id if sale_order else False
            lead_id = sale_order[0].opportunity_id.id if sale_order and sale_order[0].opportunity_id else False

            inv_dt = fields.Datetime.to_datetime(move.invoice_date or move.date) or fields.Datetime.now()

            # 1. Hóa đơn vào sổ (Posted)
            if 'state' in vals and pre['state'] != 'posted' and move.state == 'posted':
                JourneyEvent.log_event(
                    customer_id=p_id,
                    stage='invoice',
                    event_type='invoice_posted',
                    record_model='account.move',
                    record_id=move.id,
                    dt=inv_dt,
                    user_id=u_id,
                    name=_("Hóa đơn đã Vào sổ (Posted): %s - Tổng tiền: %s") % (move.name, move.amount_total),
                    lead_id=lead_id,
                    order_id=order_id,
                )

            # 2. Hóa đơn thanh toán (Paid)
            if 'payment_state' in vals and pre['payment_state'] not in ('paid', 'in_payment') and move.payment_state in ('paid', 'in_payment'):
                JourneyEvent.log_event(
                    customer_id=p_id,
                    stage='invoice',
                    event_type='invoice_paid',
                    record_model='account.move',
                    record_id=move.id,
                    dt=move.write_date or fields.Datetime.now(),
                    user_id=u_id,
                    name=_("Hóa đơn đã Thanh toán thành công: %s") % (move.name,),
                    lead_id=lead_id,
                    order_id=order_id,
                )

        return res
