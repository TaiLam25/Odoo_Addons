# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        if self.env.context.get('skip_journey_tracking'):
            return orders

        JourneyEvent = self.env['sgt.customer.journey.event'].sudo()
        for order in orders:
            if order.partner_id:
                p_id = order.partner_id.id
                u_id = order.user_id.id or self.env.user.id
                lead_id = order.opportunity_id.id if order.opportunity_id else False

                JourneyEvent.log_event(
                    customer_id=p_id,
                    stage='sale',
                    event_type='quotation_created',
                    record_model='sale.order',
                    record_id=order.id,
                    dt=order.create_date or order.date_order,
                    user_id=u_id,
                    name=_("Tạo Báo giá: %s (%s)") % (order.name, order.amount_total),
                    lead_id=lead_id,
                    order_id=order.id,
                )
        return orders

    def write(self, vals):
        if self.env.context.get('skip_journey_tracking'):
            return super().write(vals)

        JourneyEvent = self.env['sgt.customer.journey.event'].sudo()
        pre_states = {order.id: order.state for order in self}
        res = super().write(vals)

        if 'state' in vals:
            for order in self:
                old_state = pre_states.get(order.id)
                if old_state != order.state and order.partner_id:
                    p_id = order.partner_id.id
                    u_id = order.user_id.id or self.env.user.id
                    lead_id = order.opportunity_id.id if order.opportunity_id else False

                    if order.state == 'sale':
                        # Kiểm tra xem khách hàng đã từng có đơn hàng thành công trước đó chưa
                        prior_sales_count = self.search_count([
                            ('partner_id', '=', p_id),
                            ('state', '=', 'sale'),
                            ('id', '!=', order.id),
                        ])
                        if prior_sales_count > 0:
                            JourneyEvent.log_event(
                                customer_id=p_id,
                                stage='repeat_purchase',
                                event_type='repeat_sale_confirmed',
                                record_model='sale.order',
                                record_id=order.id,
                                dt=order.date_order or fields.Datetime.now(),
                                user_id=u_id,
                                name=_("Khách hàng Mua lại (Repeat Purchase): %s - Tổng tiền: %s") % (order.name, order.amount_total),
                                lead_id=lead_id,
                                order_id=order.id,
                            )
                        else:
                            JourneyEvent.log_event(
                                customer_id=p_id,
                                stage='sale',
                                event_type='sale_confirmed',
                                record_model='sale.order',
                                record_id=order.id,
                                dt=order.date_order or fields.Datetime.now(),
                                user_id=u_id,
                                name=_("Xác nhận Đơn bán hàng (Sale): %s - Tổng tiền: %s") % (order.name, order.amount_total),
                                lead_id=lead_id,
                                order_id=order.id,
                            )
                    elif order.state == 'cancel':
                        JourneyEvent.log_event(
                            customer_id=p_id,
                            stage='sale',
                            event_type='order_cancelled',
                            record_model='sale.order',
                            record_id=order.id,
                            user_id=u_id,
                            name=_("Hủy Đơn bán hàng: %s") % (order.name,),
                            lead_id=lead_id,
                            order_id=order.id,
                        )
        return res
