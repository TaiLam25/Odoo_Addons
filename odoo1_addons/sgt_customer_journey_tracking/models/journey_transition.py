# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class SgtCustomerJourneyTransition(models.Model):
    _name = 'sgt.customer.journey.transition'
    _description = 'Phân tích Thời gian Chuyển đổi & Bottleneck Hành trình'
    _order = 'start_datetime desc, id desc'

    name = fields.Char(string='Tên Chuyển đổi', compute='_compute_name', store=True)

    customer_id = fields.Many2one(
        'res.partner',
        string='Khách hàng (Customer)',
        required=True,
        ondelete='cascade',
        index=True,
    )
    lead_id = fields.Many2one(
        'crm.lead',
        string='Lead / Cơ hội liên quan',
        ondelete='set null',
        index=True,
    )
    order_id = fields.Many2one(
        'sale.order',
        string='Đơn hàng liên quan',
        ondelete='set null',
        index=True,
    )
    transition_type = fields.Selection([
        ('lead_to_contact', '1. Lead -> Contact'),
        ('contact_to_deal', '2. Contact -> Deal'),
        ('deal_to_sale', '3. Deal -> Sale (Chốt đơn)'),
        ('sale_to_invoice', '4. Sale -> Invoice (Hóa đơn)'),
        ('invoice_to_repeat', '5. Invoice -> Repeat Purchase (Tái mua)'),
    ], string='Bước Chuyển đổi (Transition)', required=True, index=True)

    from_stage = fields.Selection([
        ('lead', 'Lead'),
        ('contact', 'Contact'),
        ('deal', 'Deal'),
        ('sale', 'Sale'),
        ('invoice', 'Invoice'),
        ('repeat_purchase', 'Repeat Purchase'),
    ], string='Từ Giai đoạn', required=True)

    to_stage = fields.Selection([
        ('lead', 'Lead'),
        ('contact', 'Contact'),
        ('deal', 'Deal'),
        ('sale', 'Sale'),
        ('invoice', 'Invoice'),
        ('repeat_purchase', 'Repeat Purchase'),
    ], string='Đến Giai đoạn', required=True)

    from_event_id = fields.Many2one(
        'sgt.customer.journey.event',
        string='Sự kiện bắt đầu',
        ondelete='set null',
    )
    to_event_id = fields.Many2one(
        'sgt.customer.journey.event',
        string='Sự kiện kết thúc',
        ondelete='set null',
    )

    start_datetime = fields.Datetime(
        string='Thời điểm bắt đầu',
        required=True,
        index=True,
    )
    end_datetime = fields.Datetime(
        string='Thời điểm kết thúc',
        required=True,
        index=True,
    )

    duration_hours = fields.Float(
        string='Thời gian (Giờ)',
        digits=(16, 2),
        aggregator='avg',
        help='Thời gian chuyển đổi thực tế tính bằng Giờ.',
    )
    duration_days = fields.Float(
        string='Thời gian (Ngày)',
        digits=(16, 2),
        aggregator='avg',
        help='Thời gian chuyển đổi thực tế tính bằng Ngày.',
    )

    is_bottleneck = fields.Boolean(
        string='Điểm nghẽn (Bottleneck)',
        default=False,
        index=True,
        help='Đánh dấu bước chuyển đổi có thời gian chờ trung bình kéo dài nhất.',
    )
    bottleneck_label = fields.Char(
        string='Đánh giá Điểm nghẽn',
        compute='_compute_bottleneck_label',
        store=False,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Công ty',
        default=lambda self: self.env.company,
        index=True,
    )

    @api.depends('is_bottleneck')
    def _compute_bottleneck_label(self):
        for rec in self:
            rec.bottleneck_label = _('[ĐIỂM NGHẼN]') if rec.is_bottleneck else _('Bình thường')

    @api.depends('customer_id.name', 'transition_type')
    def _compute_name(self):
        type_labels = dict(self._fields['transition_type'].selection)
        for rec in self:
            label = type_labels.get(rec.transition_type, rec.transition_type or '')
            c_name = rec.customer_id.name or _('Khách hàng')
            rec.name = f"{c_name} | {label}"

    @api.model
    def _update_transitions_for_partner(self, partner_id, lead_id=None, order_id=None):
        """
        Tính toán chính xác các mốc thời gian chuyển đổi cho từng giao dịch của một khách hàng:
        - Không gộp chung các giao dịch khác nhau của cùng 1 khách hàng.
        - Phải có đủ mốc bắt đầu và kết thúc với end_datetime >= start_datetime.
        """
        if not partner_id:
            return

        Event = self.env['sgt.customer.journey.event']
        events = Event.search([('customer_id', '=', partner_id)], order='datetime asc, id asc')
        if not events:
            return

        # Phân nhóm sự kiện theo giao dịch (Transaction / Journey Chain)
        # Nhóm theo lead_id hoặc order_id
        lead_ids = set(events.mapped('lead_id.id')) - {False}
        order_ids = set(events.mapped('order_id.id')) - {False}

        # 1. Xử lý các chuỗi có lead_id
        for l_id in lead_ids:
            l_events = events.filtered(lambda e: e.lead_id and e.lead_id.id == l_id)
            self._process_transaction_chain(partner_id, l_events, lead_id=l_id)

        # 2. Xử lý các chuỗi chỉ có order_id mà không có lead_id
        for o_id in order_ids:
            o_events = events.filtered(lambda e: e.order_id and e.order_id.id == o_id and not e.lead_id)
            if o_events:
                self._process_transaction_chain(partner_id, o_events, order_id=o_id)

        # 3. Xử lý bước Mua lại (Repeat Purchase)
        repeat_events = events.filtered(lambda e: e.stage == 'repeat_purchase')
        first_sale_events = events.filtered(lambda e: e.stage in ('sale', 'invoice'))
        if repeat_events and first_sale_events:
            first_event = first_sale_events[0]
            for rep in repeat_events:
                if rep.datetime >= first_event.datetime and rep.id != first_event.id:
                    self._create_or_update_transition(
                        customer_id=partner_id,
                        transition_type='invoice_to_repeat',
                        from_stage='invoice',
                        to_stage='repeat_purchase',
                        from_event=first_event,
                        to_event=rep,
                        order_id=rep.order_id.id if rep.order_id else False,
                    )

        # Cập nhật cờ Điểm nghẽn (Bottleneck)
        self._update_bottleneck_flags()

    @api.model
    def _process_transaction_chain(self, partner_id, t_events, lead_id=None, order_id=None):
        """Xử lý từng bước trong một chuỗi giao dịch cụ thể."""
        e_lead = t_events.filtered(lambda e: e.stage == 'lead')[:1]
        e_contact = t_events.filtered(lambda e: e.stage == 'contact')[:1]
        e_deal = t_events.filtered(lambda e: e.stage == 'deal')[:1]
        e_sale = t_events.filtered(lambda e: e.stage == 'sale' and e.event_type == 'sale_confirmed')[:1]
        if not e_sale:
            e_sale = t_events.filtered(lambda e: e.stage == 'sale')[:1]
        e_invoice = t_events.filtered(lambda e: e.stage == 'invoice' and e.event_type in ('invoice_posted', 'invoice_paid'))[:1]
        if not e_invoice:
            e_invoice = t_events.filtered(lambda e: e.stage == 'invoice')[:1]

        # Bước 1: Lead -> Contact
        if e_lead and e_contact and e_contact.datetime >= e_lead.datetime:
            self._create_or_update_transition(
                customer_id=partner_id,
                transition_type='lead_to_contact',
                from_stage='lead',
                to_stage='contact',
                from_event=e_lead,
                to_event=e_contact,
                lead_id=lead_id,
                order_id=order_id,
            )

        # Bước 2: Contact -> Deal
        if e_contact and e_deal and e_deal.datetime >= e_contact.datetime:
            self._create_or_update_transition(
                customer_id=partner_id,
                transition_type='contact_to_deal',
                from_stage='contact',
                to_stage='deal',
                from_event=e_contact,
                to_event=e_deal,
                lead_id=lead_id,
                order_id=order_id,
            )

        # Bước 3: Deal -> Sale
        if e_deal and e_sale and e_sale.datetime >= e_deal.datetime:
            self._create_or_update_transition(
                customer_id=partner_id,
                transition_type='deal_to_sale',
                from_stage='deal',
                to_stage='sale',
                from_event=e_deal,
                to_event=e_sale,
                lead_id=lead_id,
                order_id=order_id,
            )

        # Bước 4: Sale -> Invoice
        if e_sale and e_invoice and e_invoice.datetime >= e_sale.datetime:
            self._create_or_update_transition(
                customer_id=partner_id,
                transition_type='sale_to_invoice',
                from_stage='sale',
                to_stage='invoice',
                from_event=e_sale,
                to_event=e_invoice,
                lead_id=lead_id,
                order_id=order_id,
            )

    @api.model
    def _create_or_update_transition(self, customer_id, transition_type, from_stage, to_stage,
                                     from_event, to_event, lead_id=None, order_id=None):
        """Tạo hoặc cập nhật mốc chuyển đổi với thời gian tính bằng Giờ và Ngày."""
        if not from_event or not to_event:
            return
        if not from_event.datetime or not to_event.datetime:
            return
        if to_event.datetime < from_event.datetime:
            return

        diff_seconds = (to_event.datetime - from_event.datetime).total_seconds()
        duration_hours = round(diff_seconds / 3600.0, 2)
        duration_days = round(diff_seconds / 86400.0, 2)

        domain = [
            ('customer_id', '=', customer_id),
            ('transition_type', '=', transition_type),
        ]
        if lead_id:
            domain.append(('lead_id', '=', lead_id))
        if order_id:
            domain.append(('order_id', '=', order_id))

        existing = self.search(domain, limit=1)
        vals = {
            'customer_id': customer_id,
            'lead_id': lead_id,
            'order_id': order_id,
            'transition_type': transition_type,
            'from_stage': from_stage,
            'to_stage': to_stage,
            'from_event_id': from_event.id,
            'to_event_id': to_event.id,
            'start_datetime': from_event.datetime,
            'end_datetime': to_event.datetime,
            'duration_hours': duration_hours,
            'duration_days': duration_days,
            'company_id': self.env.company.id,
        }

        if existing:
            existing.write(vals)
            return existing
        else:
            return self.create(vals)

    @api.model
    def _update_bottleneck_flags(self):
        """
        Xác định Điểm nghẽn (Bottleneck):
        - Tính thời gian chuyển đổi trung bình (duration_days) cho từng bước trong 5 bước.
        - Bước có thời gian chuyển đổi trung bình dài nhất được xác định là Bottleneck.
        - Đánh dấu is_bottleneck = True cho tất cả bản ghi thuộc bước đó.
        - Phân biệt rõ trường hợp không có dữ liệu với trường hợp bằng 0.
        """
        transitions = self.search([])
        if not transitions:
            return

        # Tính trung bình theo từng transition_type
        type_stats = {}
        for rec in transitions:
            stats = type_stats.setdefault(rec.transition_type, {'total_days': 0.0, 'count': 0})
            stats['total_days'] += rec.duration_days
            stats['count'] += 1

        bottleneck_type = None
        max_avg_days = -1.0

        for t_type, data in type_stats.items():
            if data['count'] > 0:
                avg = data['total_days'] / data['count']
                if avg > max_avg_days and avg > 0:
                    max_avg_days = avg
                    bottleneck_type = t_type

        # Cập nhật cờ
        for rec in transitions:
            is_bn = (rec.transition_type == bottleneck_type) if bottleneck_type else False
            if rec.is_bottleneck != is_bn:
                rec.is_bottleneck = is_bn

    @api.model
    def compute_all_transitions(self):
        """Tính toán lại toàn bộ transitions và xác định bottleneck cho toàn hệ thống."""
        partners = self.env['sgt.customer.journey.event'].search([]).mapped('customer_id')
        for p in partners:
            self._update_transitions_for_partner(p.id)
        self._update_bottleneck_flags()
        return True
