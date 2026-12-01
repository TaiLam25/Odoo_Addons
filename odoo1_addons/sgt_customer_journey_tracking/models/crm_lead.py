# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    @api.model_create_multi
    def create(self, vals_list):
        leads = super().create(vals_list)
        if self.env.context.get('skip_journey_tracking'):
            return leads

        JourneyEvent = self.env['sgt.customer.journey.event'].sudo()
        for lead in leads:
            if lead.partner_id:
                p_id = lead.partner_id.id
                u_id = lead.user_id.id or self.env.user.id
                dt = lead.create_date

                if lead.type == 'lead':
                    JourneyEvent.log_event(
                        customer_id=p_id,
                        stage='lead',
                        event_type='lead_created',
                        record_model='crm.lead',
                        record_id=lead.id,
                        dt=dt,
                        user_id=u_id,
                        name=_("Tạo Lead mới: %s") % (lead.name,),
                        lead_id=lead.id,
                    )
                else:
                    JourneyEvent.log_event(
                        customer_id=p_id,
                        stage='deal',
                        event_type='deal_created',
                        record_model='crm.lead',
                        record_id=lead.id,
                        dt=dt,
                        user_id=u_id,
                        name=_("Tạo Cơ hội / Deal mới: %s") % (lead.name,),
                        lead_id=lead.id,
                    )
        return leads

    def write(self, vals):
        if self.env.context.get('skip_journey_tracking'):
            return super().write(vals)

        JourneyEvent = self.env['sgt.customer.journey.event'].sudo()
        pre_data = {}
        for lead in self:
            pre_data[lead.id] = {
                'partner_id': lead.partner_id.id if lead.partner_id else False,
                'type': lead.type,
                'stage_id': lead.stage_id.id if lead.stage_id else False,
                'is_won': bool(lead.stage_id.is_won) if lead.stage_id else False,
                'active': lead.active,
            }

        res = super().write(vals)

        for lead in self:
            pre = pre_data.get(lead.id)
            if not pre:
                continue

            partner_id = lead.partner_id.id if lead.partner_id else False
            if not partner_id:
                continue

            u_id = lead.user_id.id or self.env.user.id

            # 1. Gắn Contact lần đầu (Chuyển tiếp Lead -> Contact)
            if 'partner_id' in vals and not pre['partner_id'] and partner_id:
                JourneyEvent.log_event(
                    customer_id=partner_id,
                    stage='contact',
                    event_type='contact_linked',
                    record_model='crm.lead',
                    record_id=lead.id,
                    user_id=u_id,
                    name=_("Gắn hồ sơ liên hệ khách hàng: %s") % (lead.partner_id.name,),
                    lead_id=lead.id,
                )

            # 2. Chuyển đổi từ Lead sang Deal/Opportunity
            if 'type' in vals and pre['type'] == 'lead' and lead.type == 'opportunity':
                JourneyEvent.log_event(
                    customer_id=partner_id,
                    stage='deal',
                    event_type='deal_created',
                    record_model='crm.lead',
                    record_id=lead.id,
                    user_id=u_id,
                    name=_("Chuyển đổi từ Lead sang Cơ hội / Deal: %s") % (lead.name,),
                    lead_id=lead.id,
                )

            # 3. Chuyển giai đoạn (Stage Change / Won)
            if 'stage_id' in vals and lead.stage_id and pre['stage_id'] != lead.stage_id.id:
                if lead.stage_id.is_won:
                    JourneyEvent.log_event(
                        customer_id=partner_id,
                        stage='deal',
                        event_type='deal_won',
                        record_model='crm.lead',
                        record_id=lead.id,
                        dt=lead.date_closed or fields.Datetime.now(),
                        user_id=u_id,
                        name=_("Deal Thành công (Won): %s - Doanh thu: %s") % (lead.name, lead.expected_revenue),
                        lead_id=lead.id,
                    )
                else:
                    JourneyEvent.log_event(
                        customer_id=partner_id,
                        stage='deal',
                        event_type='deal_stage_changed',
                        record_model='crm.lead',
                        record_id=lead.id,
                        user_id=u_id,
                        name=_("Chuyển giai đoạn Deal: %s -> %s") % (lead.name, lead.stage_id.name or ''),
                        lead_id=lead.id,
                    )

            # 4. Đánh dấu Thất bại (Lost)
            if 'active' in vals and pre['active'] and not lead.active and not (lead.stage_id and lead.stage_id.is_won):
                JourneyEvent.log_event(
                    customer_id=partner_id,
                    stage='deal',
                    event_type='deal_lost',
                    record_model='crm.lead',
                    record_id=lead.id,
                    user_id=u_id,
                    name=_("Deal Thất bại (Lost): %s") % (lead.name,),
                    lead_id=lead.id,
                )

        return res
