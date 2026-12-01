# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    journey_event_ids = fields.One2many(
        'sgt.customer.journey.event',
        'customer_id',
        string='Lịch sử Hành trình',
        readonly=True,
    )
    journey_transition_ids = fields.One2many(
        'sgt.customer.journey.transition',
        'customer_id',
        string='Thời gian Chuyển đổi',
        readonly=True,
    )
    journey_current_stage = fields.Selection([
        ('lead', 'Lead (Đầu mối)'),
        ('contact', 'Contact (Hồ sơ)'),
        ('deal', 'Deal (Cơ hội)'),
        ('sale', 'Sale (Đơn bán)'),
        ('invoice', 'Invoice (Hóa đơn)'),
        ('repeat_purchase', 'Repeat Purchase (Mua lại)'),
    ], string='Giai đoạn Hiện tại', compute='_compute_journey_status', store=True, index=True)

    journey_event_count = fields.Integer(
        string='Tổng số Sự kiện',
        compute='_compute_journey_status',
        store=True,
    )
    journey_has_repeat_purchase = fields.Boolean(
        string='Đã Mua lại',
        compute='_compute_journey_status',
        store=True,
    )
    journey_has_bottleneck = fields.Boolean(
        string='Đang Gặp Điểm Nghẽn',
        compute='_compute_journey_bottleneck',
        store=False,
    )
    journey_bottleneck_description = fields.Char(
        string='Mô tả Điểm nghẽn',
        compute='_compute_journey_bottleneck',
        store=False,
    )

    @api.depends('journey_event_ids.stage')
    def _compute_journey_status(self):
        for partner in self:
            events = partner.journey_event_ids
            partner.journey_event_count = len(events)
            if not events:
                partner.journey_current_stage = False
                partner.journey_has_repeat_purchase = False
                continue

            stages = set(events.mapped('stage'))
            if 'repeat_purchase' in stages:
                partner.journey_current_stage = 'repeat_purchase'
                partner.journey_has_repeat_purchase = True
            elif 'invoice' in stages:
                partner.journey_current_stage = 'invoice'
                partner.journey_has_repeat_purchase = False
            elif 'sale' in stages:
                partner.journey_current_stage = 'sale'
                partner.journey_has_repeat_purchase = False
            elif 'deal' in stages:
                partner.journey_current_stage = 'deal'
                partner.journey_has_repeat_purchase = False
            elif 'contact' in stages:
                partner.journey_current_stage = 'contact'
                partner.journey_has_repeat_purchase = False
            elif 'lead' in stages:
                partner.journey_current_stage = 'lead'
                partner.journey_has_repeat_purchase = False
            else:
                partner.journey_current_stage = False
                partner.journey_has_repeat_purchase = False

    @api.depends('journey_transition_ids.is_bottleneck', 'journey_transition_ids.duration_days')
    def _compute_journey_bottleneck(self):
        for partner in self:
            bn_transitions = partner.journey_transition_ids.filtered('is_bottleneck')
            partner.journey_has_bottleneck = bool(bn_transitions)
            if bn_transitions:
                max_trans = max(bn_transitions, key=lambda t: t.duration_days)
                t_label = dict(max_trans._fields['transition_type'].selection).get(max_trans.transition_type, max_trans.transition_type)
                partner.journey_bottleneck_description = _("Khách hàng đang gặp điểm nghẽn tại bước '%s' (Kéo dài %.1f ngày / %.1f giờ).") % (
                    t_label, max_trans.duration_days, max_trans.duration_hours
                )
            else:
                partner.journey_bottleneck_description = False

    @api.model_create_multi
    def create(self, vals_list):
        partners = super().create(vals_list)
        if self.env.context.get('skip_journey_tracking'):
            return partners

        JourneyEvent = self.env['sgt.customer.journey.event'].sudo()
        for partner in partners:
            JourneyEvent.log_event(
                customer_id=partner.id,
                stage='contact',
                event_type='contact_created',
                record_model='res.partner',
                record_id=partner.id,
                dt=partner.create_date,
                user_id=partner.user_id.id if hasattr(partner, 'user_id') and partner.user_id else self.env.user.id,
                name=_("Tạo hồ sơ khách hàng mới: %s") % (partner.name or ''),
            )
        return partners

    def action_view_journey_timeline(self):
        """Mở danh sách các sự kiện hành trình của khách hàng này."""
        self.ensure_one()
        return {
            'name': _('Hành trình khách hàng: %s') % (self.name,),
            'type': 'ir.actions.act_window',
            'res_model': 'sgt.customer.journey.event',
            'view_mode': 'list,form',
            'domain': [('customer_id', '=', self.id)],
            'context': {'default_customer_id': self.id},
        }
