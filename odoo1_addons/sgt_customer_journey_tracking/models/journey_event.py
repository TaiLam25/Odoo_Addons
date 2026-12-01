# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class SgtCustomerJourneyEvent(models.Model):
    _name = 'sgt.customer.journey.event'
    _description = 'Lịch sử Sự kiện Hành trình Khách hàng'
    _order = 'datetime desc, id desc'

    customer_id = fields.Many2one(
        'res.partner',
        string='Khách hàng (Customer)',
        required=True,
        ondelete='cascade',
        index=True,
        help='Hồ sơ khách hàng / liên hệ gắn với sự kiện hành trình này.',
    )
    stage = fields.Selection([
        ('lead', 'Lead (Đầu mối)'),
        ('contact', 'Contact (Hồ sơ)'),
        ('deal', 'Deal (Cơ hội)'),
        ('sale', 'Sale (Đơn bán)'),
        ('invoice', 'Invoice (Hóa đơn)'),
        ('repeat_purchase', 'Repeat Purchase (Mua lại)'),
    ], string='Giai đoạn (Stage)', required=True, index=True)

    event_type = fields.Selection([
        ('lead_created', 'Tạo Lead mới'),
        ('contact_linked', 'Gắn hồ sơ liên hệ'),
        ('contact_created', 'Tạo hồ sơ khách hàng mới'),
        ('deal_created', 'Tạo Cơ hội / Deal mới'),
        ('deal_stage_changed', 'Chuyển giai đoạn Deal'),
        ('deal_won', 'Deal Thành công (Won)'),
        ('deal_lost', 'Deal Thất bại (Lost)'),
        ('quotation_created', 'Tạo Báo giá'),
        ('sale_confirmed', 'Xác nhận Đơn hàng (Sale)'),
        ('repeat_sale_confirmed', 'Khách hàng Mua lại (Repeat Purchase)'),
        ('invoice_created', 'Khởi tạo Hóa đơn'),
        ('invoice_posted', 'Hóa đơn đã Vào sổ (Posted)'),
        ('invoice_paid', 'Hóa đơn đã Thanh toán (Paid)'),
        ('order_cancelled', 'Hủy Đơn bán hàng'),
    ], string='Loại sự kiện (Event Type)', required=True, index=True)

    name = fields.Char(string='Chi tiết sự kiện', required=True)

    record_model = fields.Char(
        string='Model nghiệp vụ (Record Model)',
        required=True,
        index=True,
        help='Tên kỹ thuật của model nguồn phát sinh sự kiện (ví dụ: crm.lead, sale.order, account.move).'
    )
    record_id = fields.Integer(
        string='ID Bản ghi (Record ID)',
        required=True,
        index=True,
        help='ID của bản ghi nguồn trong cơ sở dữ liệu.'
    )
    record_ref = fields.Char(
        string='Tham chiếu nguồn',
        compute='_compute_record_ref',
        store=False,
        help='Tên hiển thị trực quan của bản ghi nguồn.'
    )

    datetime = fields.Datetime(
        string='Thời điểm (Datetime)',
        default=fields.Datetime.now,
        required=True,
        index=True,
        help='Thời gian thực tế sự kiện xảy ra.'
    )
    user_id = fields.Many2one(
        'res.users',
        string='Người thực hiện (User)',
        default=lambda self: self.env.user,
        index=True,
        help='Nhân viên hoặc người dùng thực hiện thao tác nghiệp vụ.'
    )

    # Quan hệ kỹ thuật để liên kết chuỗi hành trình chính xác từng giao dịch
    lead_id = fields.Many2one(
        'crm.lead',
        string='Lead/Deal liên quan',
        ondelete='set null',
        index=True,
    )
    order_id = fields.Many2one(
        'sale.order',
        string='Đơn hàng liên quan',
        ondelete='set null',
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Công ty',
        default=lambda self: self.env.company,
        index=True,
    )

    @api.depends('record_model', 'record_id')
    def _compute_record_ref(self):
        for rec in self:
            if rec.record_model and rec.record_id and rec.record_model in self.env:
                try:
                    target = self.env[rec.record_model].browse(rec.record_id).exists()
                    rec.record_ref = target.display_name if target else f"{rec.record_model} #{rec.record_id} (Đã xóa)"
                except Exception:
                    rec.record_ref = f"{rec.record_model} #{rec.record_id}"
            else:
                rec.record_ref = f"{rec.record_model or ''} #{rec.record_id or 0}"

    def action_open_record(self):
        """Mở bản ghi nghiệp vụ nguồn một cách an toàn."""
        self.ensure_one()
        if not self.record_model or not self.record_id:
            return False

        if self.record_model not in self.env:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Model không hợp lệ'),
                    'message': _('Model %s không tồn tại trong hệ thống.') % (self.record_model,),
                    'type': 'danger',
                }
            }

        target = self.env[self.record_model].browse(self.record_id).exists()
        if not target:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Bản ghi không tồn tại'),
                    'message': _('Bản ghi nguồn (%s #%s) có thể đã bị xóa khỏi hệ thống.') % (self.record_model, self.record_id),
                    'type': 'warning',
                }
            }

        return {
            'type': 'ir.actions.act_window',
            'res_model': self.record_model,
            'res_id': self.record_id,
            'view_mode': 'form',
            'target': 'current',
        }

    @api.model
    def log_event(self, customer_id, stage, event_type, record_model, record_id,
                  user_id=None, dt=None, name=None, lead_id=None, order_id=None):
        """
        Ghi nhận sự kiện hành trình với cơ chế chống trùng lặp chặt chẽ:
        1. Kiểm tra sự kiện trùng khóa (customer_id, stage, event_type, record_model, record_id).
        2. Nếu sự kiện vừa xảy ra trong vòng 60 giây hoặc đã ghi nhận trạng thái cuối (won/sale/invoice), bỏ qua để không spam event.
        3. Tự động tính toán lại mốc chuyển đổi (transitions).
        """
        if not customer_id or not stage or not event_type or not record_model or not record_id:
            _logger.warning("Bỏ qua ghi nhận event do thiếu thông tin bắt buộc: customer=%s, stage=%s, event=%s",
                            customer_id, stage, event_type)
            return False

        event_time = dt or fields.Datetime.now()
        acting_user_id = user_id or self.env.user.id

        # Kiểm tra trùng lặp
        domain = [
            ('customer_id', '=', customer_id),
            ('stage', '=', stage),
            ('event_type', '=', event_type),
            ('record_model', '=', record_model),
            ('record_id', '=', record_id),
        ]
        existing = self.search(domain, order='datetime desc, id desc', limit=1)
        if existing:
            # Nếu sự kiện một lần (lead_created, deal_won, sale_confirmed, invoice_posted, repeat_sale_confirmed) đã tồn tại -> không tạo lại
            one_time_events = ['lead_created', 'contact_created', 'deal_created', 'deal_won',
                               'sale_confirmed', 'repeat_sale_confirmed', 'invoice_posted', 'invoice_paid']
            if event_type in one_time_events:
                return existing

            # Với các sự kiện khác, nếu vừa ghi nhận trong vòng 60 giây -> bỏ qua
            if existing.datetime and abs((event_time - existing.datetime).total_seconds()) < 60:
                return existing

        vals = {
            'customer_id': customer_id,
            'stage': stage,
            'event_type': event_type,
            'name': name or f"{dict(self._fields['event_type'].selection).get(event_type, event_type)}",
            'record_model': record_model,
            'record_id': record_id,
            'datetime': event_time,
            'user_id': acting_user_id,
            'lead_id': lead_id,
            'order_id': order_id,
            'company_id': self.env.company.id,
        }
        event = self.create(vals)

        # Cập nhật chuyển đổi hành trình (Transitions)
        try:
            self.env['sgt.customer.journey.transition'].sudo()._update_transitions_for_partner(
                partner_id=customer_id,
                lead_id=lead_id,
                order_id=order_id,
            )
        except Exception as e:
            _logger.warning("Lỗi cập nhật transitions cho partner %s: %s", customer_id, str(e))

        return event

    @api.model
    def action_init_history_from_existing_data(self):
        """
        Khởi tạo lịch sử hành trình từ dữ liệu thực tế sẵn có trong hệ thống:
        - crm.lead (Lead/Deal/Won/Lost)
        - sale.order (Quotation/Sale/Repeat)
        - account.move (Invoice Posted/Paid)
        Đảm bảo 100% dữ liệu thật, không tạo dữ liệu giả.
        """
        _logger.info("Bắt đầu khởi tạo lịch sử hành trình từ dữ liệu thực tế...")
        created_events = 0

        # 1. Quét crm.lead có partner_id
        leads = self.env['crm.lead'].with_context(active_test=False).search([('partner_id', '!=', False)])
        for lead in leads:
            p_id = lead.partner_id.id
            u_id = lead.user_id.id or self.env.user.id
            l_create = lead.create_date

            # Event 1: Tạo Lead / Deal
            if lead.type == 'lead':
                self.log_event(
                    customer_id=p_id,
                    stage='lead',
                    event_type='lead_created',
                    record_model='crm.lead',
                    record_id=lead.id,
                    dt=l_create,
                    user_id=u_id,
                    name=_("Tạo Lead: %s") % (lead.name,),
                    lead_id=lead.id,
                )
                created_events += 1
                # Event 2: Gắn hồ sơ Contact
                self.log_event(
                    customer_id=p_id,
                    stage='contact',
                    event_type='contact_linked',
                    record_model='crm.lead',
                    record_id=lead.id,
                    dt=l_create,
                    user_id=u_id,
                    name=_("Gắn hồ sơ liên hệ khách hàng: %s") % (lead.partner_id.name,),
                    lead_id=lead.id,
                )
                created_events += 1
            else:
                self.log_event(
                    customer_id=p_id,
                    stage='deal',
                    event_type='deal_created',
                    record_model='crm.lead',
                    record_id=lead.id,
                    dt=l_create,
                    user_id=u_id,
                    name=_("Tạo Cơ hội / Deal: %s") % (lead.name,),
                    lead_id=lead.id,
                )
                created_events += 1

            # Event 3: Deal Won / Lost
            if lead.stage_id.is_won:
                won_time = lead.date_closed or lead.write_date or l_create
                self.log_event(
                    customer_id=p_id,
                    stage='deal',
                    event_type='deal_won',
                    record_model='crm.lead',
                    record_id=lead.id,
                    dt=won_time,
                    user_id=u_id,
                    name=_("Deal Thành công (Won): %s - Doanh thu: %s") % (lead.name, lead.expected_revenue),
                    lead_id=lead.id,
                )
                created_events += 1
            elif not lead.active and not lead.stage_id.is_won:
                self.log_event(
                    customer_id=p_id,
                    stage='deal',
                    event_type='deal_lost',
                    record_model='crm.lead',
                    record_id=lead.id,
                    dt=lead.write_date or l_create,
                    user_id=u_id,
                    name=_("Deal Thất bại (Lost): %s") % (lead.name,),
                    lead_id=lead.id,
                )
                created_events += 1

        # 2. Quét sale.order có partner_id
        orders = self.env['sale.order'].search([('partner_id', '!=', False)], order='date_order asc, id asc')
        partner_confirmed_orders = {}
        for order in orders:
            p_id = order.partner_id.id
            u_id = order.user_id.id or self.env.user.id
            lead_id = order.opportunity_id.id if order.opportunity_id else False

            # Báo giá
            self.log_event(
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
            created_events += 1

            # Đơn hàng xác nhận
            if order.state == 'sale':
                prior_count = partner_confirmed_orders.get(p_id, 0)
                if prior_count > 0:
                    self.log_event(
                        customer_id=p_id,
                        stage='repeat_purchase',
                        event_type='repeat_sale_confirmed',
                        record_model='sale.order',
                        record_id=order.id,
                        dt=order.date_order or order.write_date,
                        user_id=u_id,
                        name=_("Khách hàng Mua lại (Repeat Purchase): %s - Tổng tiền: %s") % (order.name, order.amount_total),
                        lead_id=lead_id,
                        order_id=order.id,
                    )
                else:
                    self.log_event(
                        customer_id=p_id,
                        stage='sale',
                        event_type='sale_confirmed',
                        record_model='sale.order',
                        record_id=order.id,
                        dt=order.date_order or order.write_date,
                        user_id=u_id,
                        name=_("Xác nhận Đơn bán hàng: %s - Tổng tiền: %s") % (order.name, order.amount_total),
                        lead_id=lead_id,
                        order_id=order.id,
                    )
                partner_confirmed_orders[p_id] = prior_count + 1
                created_events += 1

        # 3. Quét account.move (Customer Invoices)
        invoices = self.env['account.move'].search([
            ('move_type', '=', 'out_invoice'),
            ('partner_id', '!=', False)
        ], order='date asc, id asc')
        for inv in invoices:
            p_id = inv.partner_id.id
            u_id = inv.invoice_user_id.id or self.env.user.id
            sale_order = inv.invoice_line_ids.mapped('sale_line_ids.order_id')
            order_id = sale_order[0].id if sale_order else False
            lead_id = sale_order[0].opportunity_id.id if sale_order and sale_order[0].opportunity_id else False

            inv_dt = fields.Datetime.to_datetime(inv.invoice_date or inv.date) or inv.create_date

            if inv.state == 'posted':
                self.log_event(
                    customer_id=p_id,
                    stage='invoice',
                    event_type='invoice_posted',
                    record_model='account.move',
                    record_id=inv.id,
                    dt=inv_dt,
                    user_id=u_id,
                    name=_("Hóa đơn đã Vào sổ: %s - Tổng tiền: %s") % (inv.name, inv.amount_total),
                    lead_id=lead_id,
                    order_id=order_id,
                )
                created_events += 1

            if inv.payment_state in ('paid', 'in_payment'):
                self.log_event(
                    customer_id=p_id,
                    stage='invoice',
                    event_type='invoice_paid',
                    record_model='account.move',
                    record_id=inv.id,
                    dt=inv.write_date or inv_dt,
                    user_id=u_id,
                    name=_("Hóa đơn đã Thanh toán: %s") % (inv.name,),
                    lead_id=lead_id,
                    order_id=order_id,
                )
                created_events += 1

        # 4. Tính toán toàn bộ transitions và xác định bottleneck
        self.env['sgt.customer.journey.transition'].sudo().compute_all_transitions()

        _logger.info("Hoàn tất khởi tạo lịch sử hành trình. Đã tạo %s events thực tế.", created_events)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Khởi tạo thành công'),
                'message': _('Đã đồng bộ %s sự kiện hành trình thực tế và tính toán điểm nghẽn (bottleneck).') % (created_events,),
                'type': 'success',
            }
        }
