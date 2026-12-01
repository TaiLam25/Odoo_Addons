# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError, AccessError


class SgtCommission(models.Model):
    _name = 'sgt.commission'
    _description = 'Bản ghi hoa hồng Sales'
    _order = 'date desc, id desc'

    name = fields.Char(string='Mã Hoa hồng', required=True, copy=False, readonly=True,
                       default=lambda self: _('Mới'))

    user_id = fields.Many2one('res.users', string='Nhân viên kinh doanh', required=True,
                              index=True)
    team_id = fields.Many2one('crm.team', string='Đội ngũ bán hàng', index=True)

    rule_id = fields.Many2one('sgt.commission.rule', string='Quy tắc áp dụng',
                              ondelete='restrict', index=True)

    trigger_source = fields.Selection([
        ('invoice_paid', 'Hóa đơn đã thanh toán'),
        ('sale_confirmed', 'Đơn bán hàng xác nhận'),
        ('crm_won', 'Cơ hội CRM Thắng (Deal Won)'),
        ('adjustment', 'Điều chỉnh / Hoàn tiền'),
    ], string='Nguồn kích hoạt', required=True, default='invoice_paid')

    # Liên kết nguồn giao dịch
    lead_id = fields.Many2one('crm.lead', string='Deal CRM nguồn', index=True, ondelete='set null')
    order_id = fields.Many2one('sale.order', string='Đơn bán hàng nguồn', index=True, ondelete='set null')
    invoice_id = fields.Many2one('account.move', string='Hóa đơn nguồn', index=True, ondelete='set null')
    partner_id = fields.Many2one('res.partner', string='Khách hàng', compute='_compute_partner_id', store=True)

    currency_id = fields.Many2one('res.currency', string='Tiền tệ',
                                  default=lambda self: self.env.company.currency_id, required=True)

    source_amount = fields.Monetary(string='Doanh thu giao dịch',
                                    help='Tổng doanh thu của giao dịch gốc (Deal, Sale Order hoặc Invoice)')
    partial_payment_ratio = fields.Float(string='Tỷ lệ thanh toán đợt', default=1.0,
                                         help='Tỷ lệ phần trăm thanh toán của đợt này (1.0 = 100%)')
    commission_base_amount = fields.Monetary(string='Doanh thu căn cứ tính',
                                             help='Giá trị doanh thu tương ứng để tính hoa hồng đợt này')
    rate = fields.Float(string='Tỷ lệ hoa hồng (%)', digits=(16, 2),
                        help='Tỷ lệ hoa hồng áp dụng theo quy tắc tại thời điểm ghi nhận')
    commission_amount = fields.Monetary(string='Số tiền hoa hồng', required=True,
                                        help='Số tiền hoa hồng được chi trả cho đợt này')

    date = fields.Date(string='Ngày phát sinh', default=fields.Date.context_today, required=True, index=True)

    # Quy trình Duyệt & Thanh toán
    state = fields.Selection([
        ('draft', 'Dự thảo'),
        ('approved', 'Đã duyệt'),
        ('paid', 'Đã thanh toán'),
        ('cancelled', 'Đã hủy'),
    ], string='Trạng thái', default='draft', required=True, index=True)

    approved_by = fields.Many2one('res.users', string='Người duyệt', readonly=True, copy=False)
    approved_date = fields.Datetime(string='Ngày giờ duyệt', readonly=True, copy=False)

    paid_by = fields.Many2one('res.users', string='Người xác nhận thanh toán', readonly=True, copy=False)
    paid_date = fields.Datetime(string='Ngày giờ thanh toán', readonly=True, copy=False)
    payment_reference = fields.Char(string='Tham chiếu thanh toán (Số UNC/Phiếu chi)', copy=False)

    note = fields.Text(string='Ghi chú & Lý do điều chỉnh')
    unique_code = fields.Char(string='Mã chống tính trùng', index=True, copy=False)

    _unique_unique_code = models.Constraint(
        'UNIQUE(unique_code)',
        'Bản ghi hoa hồng cho giao dịch nguồn này đã tồn tại trong hệ thống!'
    )

    @api.depends('order_id', 'invoice_id', 'lead_id')
    def _compute_partner_id(self):
        for rec in self:
            partner = False
            if rec.order_id and rec.order_id.partner_id:
                partner = rec.order_id.partner_id
            elif rec.invoice_id and rec.invoice_id.partner_id:
                partner = rec.invoice_id.partner_id
            elif rec.lead_id and rec.lead_id.partner_id:
                partner = rec.lead_id.partner_id
            rec.partner_id = partner

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('Mới')) == _('Mới'):
                vals['name'] = self.env['ir.sequence'].next_by_code('sgt.commission') or _('Mới')
        return super().create(vals_list)

    def write(self, vals):
        # Chặn nhân viên Sales thông thường tự ý chỉnh sửa số tiền hoa hồng hoặc trạng thái
        user = self.env.user
        is_manager = user.has_group('sales_team.group_sale_manager') or user.has_group('base.group_system')
        is_accountant = user.has_group('account.group_account_invoice') or user.has_group('account.group_account_user')

        protected_financial_fields = {'commission_amount', 'rate', 'commission_base_amount', 'source_amount'}
        if not (is_manager or is_accountant) and any(f in vals for f in protected_financial_fields):
            raise AccessError(_('Chỉ Quản lý bán hàng hoặc Kế toán mới có quyền điều chỉnh số liệu hoa hồng!'))

        # Chặn sửa đổi khi đã Paid trừ Admin
        if not user.has_group('base.group_system'):
            for rec in self:
                if rec.state == 'paid' and any(k != 'note' for k in vals.keys()):
                    raise UserError(_('Không thể chỉnh sửa khoản hoa hồng đã được thanh toán hoàn tất!'))

        return super().write(vals)

    def unlink(self):
        user = self.env.user
        is_admin = user.has_group('base.group_system')
        for rec in self:
            if rec.state in ('approved', 'paid') and not is_admin:
                raise UserError(_('Không được phép xóa bản ghi hoa hồng đã Duyệt hoặc đã Thanh toán! Vui lòng thực hiện Hủy hoặc Điều chỉnh.'))
        return super().unlink()

    # ================= CÁC HÀNH ĐỘNG DUYỆT & THANH TOÁN (SERVER-SIDE CHECK) =================

    def action_approve(self):
        """Duyệt hoa hồng: Chỉ Quản lý Sales hoặc Admin mới có quyền."""
        user = self.env.user
        if not (user.has_group('sales_team.group_sale_manager') or user.has_group('base.group_system')):
            raise AccessError(_('Chỉ Quản lý Sales hoặc Quản trị viên mới có quyền duyệt hoa hồng!'))

        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Chỉ có thể duyệt khoản hoa hồng đang ở trạng thái Dự thảo!'))
            rec.write({
                'state': 'approved',
                'approved_by': user.id,
                'approved_date': fields.Datetime.now(),
            })

    def action_paid(self):
        """Xác nhận thanh toán hoa hồng: Chỉ Kế toán hoặc Admin mới có quyền."""
        user = self.env.user
        can_pay = (user.has_group('account.group_account_invoice') or
                   user.has_group('account.group_account_user') or
                   user.has_group('base.group_system'))
        if not can_pay:
            raise AccessError(_('Chỉ Kế toán hoặc Quản trị viên mới có quyền xác nhận chi trả hoa hồng!'))

        for rec in self:
            if rec.state != 'approved':
                raise UserError(_('Khoản hoa hồng phải được Duyệt trước khi xác nhận Thanh toán!'))
            rec.write({
                'state': 'paid',
                'paid_by': user.id,
                'paid_date': fields.Datetime.now(),
            })

    def action_cancel(self):
        """Hủy khoản hoa hồng: Quản lý hoặc Kế toán."""
        user = self.env.user
        can_cancel = (user.has_group('sales_team.group_sale_manager') or
                      user.has_group('account.group_account_invoice') or
                      user.has_group('base.group_system'))
        if not can_cancel:
            raise AccessError(_('Bạn không có quyền hủy khoản hoa hồng này!'))

        for rec in self:
            if rec.state == 'paid' and not user.has_group('base.group_system'):
                raise UserError(_('Khoản hoa hồng đã thanh toán không thể hủy trực tiếp, vui lòng tạo giao dịch điều chỉnh!'))
            rec.write({'state': 'cancelled'})

    def action_draft(self):
        """Chuyển về dự thảo (Dành cho Manager hoặc Admin)."""
        user = self.env.user
        if not (user.has_group('sales_team.group_sale_manager') or user.has_group('base.group_system')):
            raise AccessError(_('Chỉ Quản lý Sales hoặc Admin mới có quyền đặt lại về Dự thảo!'))
        for rec in self:
            rec.write({
                'state': 'draft',
                'approved_by': False,
                'approved_date': False,
                'paid_by': False,
                'paid_date': False,
            })

    # ================= HÀNH ĐỘNG CRON TỰ ĐỘNG QUÉT VÀ TÍNH HOA HỒNG =================

    @api.model
    def _cron_recompute_commissions(self):
        """
        Cron định kỳ: Quét toàn bộ giao dịch đủ điều kiện và tự động tính hoa hồng an toàn (Idempotent).
        Không tạo bản ghi trùng lặp nhờ kiểm tra unique_code và doanh thu lũy kế.
        """
        # 1. Quét Hóa đơn đã thanh toán / thanh toán một phần
        paid_invoices = self.env['account.move'].search([
            ('state', '=', 'posted'),
            ('move_type', '=', 'out_invoice'),
            ('payment_state', 'in', ('paid', 'in_payment', 'partial')),
        ])
        for inv in paid_invoices:
            inv._generate_invoice_commissions()

        # 2. Quét Đơn bán hàng đã xác nhận
        confirmed_orders = self.env['sale.order'].search([
            ('state', '=', 'sale'),
        ])
        for order in confirmed_orders:
            order._generate_sale_order_commissions()

        # 3. Quét Cơ hội CRM Thắng
        won_leads = self.env['crm.lead'].search([
            ('probability', '=', 100.0),
        ])
        for lead in won_leads:
            lead._generate_lead_commissions()

