# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class SgtCommissionRule(models.Model):
    _name = 'sgt.commission.rule'
    _description = 'Quy tắc hoa hồng Sales'
    _order = 'sequence, id desc'

    name = fields.Char(string='Tên Quy tắc', required=True)
    active = fields.Boolean(string='Hoạt động', default=True)
    sequence = fields.Integer(string='Độ ưu tiên', default=10, help='Số nhỏ hơn có độ ưu tiên cao hơn khi xét điều kiện trùng nhau')

    trigger_source = fields.Selection([
        ('invoice_paid', 'Hóa đơn đã thanh toán (Tính theo tỷ lệ thực thu)'),
        ('sale_confirmed', 'Đơn bán hàng xác nhận (Sale Order Confirmed)'),
        ('crm_won', 'Cơ hội CRM chuyển sang Thắng (Lead/Deal Won)'),
    ], string='Nguồn kích hoạt', required=True, default='invoice_paid',
       help='Thời điểm giao dịch đủ điều kiện được ghi nhận hoa hồng')

    calculation_basis = fields.Selection([
        ('untaxed', 'Doanh thu trước thuế (Amount Untaxed)'),
        ('total', 'Tổng doanh thu gồm thuế (Amount Total)'),
    ], string='Căn cứ tính doanh thu', required=True, default='untaxed',
       help='Xác định giá trị đơn hàng/hóa đơn dùng làm căn cứ tính hoa hồng')

    rule_type = fields.Selection([
        ('flat', 'Tỷ lệ cố định (%)'),
        ('tiered', 'Bậc lũy tiến theo doanh thu'),
    ], string='Loại quy tắc', required=True, default='flat')

    rate = fields.Float(string='Tỷ lệ hoa hồng (%)', default=0.0, digits=(16, 2))
    min_amount = fields.Monetary(string='Ngưỡng doanh thu tối thiểu', default=0.0,
                                 help='Giao dịch có doanh thu nhỏ hơn ngưỡng này sẽ không phát sinh hoa hồng')

    currency_id = fields.Many2one('res.currency', string='Tiền tệ',
                                  default=lambda self: self.env.company.currency_id)

    tier_ids = fields.One2many('sgt.commission.rule.tier', 'rule_id', string='Các bậc doanh thu lũy tiến')

    # Phạm vi áp dụng
    apply_to = fields.Selection([
        ('all', 'Áp dụng chung toàn bộ'),
        ('user', 'Theo Nhân viên kinh doanh cụ thể'),
        ('team', 'Theo Đội ngũ bán hàng (Sales Team)'),
        ('product', 'Theo Sản phẩm cụ thể'),
    ], string='Phạm vi áp dụng', required=True, default='all')

    user_ids = fields.Many2many('res.users', 'sgt_commission_rule_user_rel',
                                'rule_id', 'user_id', string='Nhân viên áp dụng')
    team_ids = fields.Many2many('crm.team', 'sgt_commission_rule_team_rel',
                                'rule_id', 'team_id', string='Đội ngũ áp dụng')
    product_ids = fields.Many2many('product.product', 'sgt_commission_rule_product_rel',
                                   'rule_id', 'product_id', string='Sản phẩm áp dụng')

    # Thời hạn hiệu lực
    date_from = fields.Date(string='Hiệu lực từ ngày')
    date_to = fields.Date(string='Hiệu lực đến ngày')

    description = fields.Text(string='Mô tả quy tắc & Ghi chú')

    @api.constrains('rate', 'min_amount', 'date_from', 'date_to')
    def _check_rule_validity(self):
        for rec in self:
            if rec.rule_type == 'flat' and (rec.rate < 0.0 or rec.rate > 100.0):
                raise ValidationError(_('Tỷ lệ hoa hồng cố định phải nằm trong khoảng từ 0%% đến 100%%!'))
            if rec.min_amount < 0.0:
                raise ValidationError(_('Ngưỡng doanh thu tối thiểu không được âm!'))
            if rec.date_from and rec.date_to and rec.date_from > rec.date_to:
                raise ValidationError(_('Ngày bắt đầu hiệu lực không được lớn hơn ngày kết thúc hiệu lực!'))

    def compute_commission_amount(self, base_amount):
        """
        Tính toán số tiền hoa hồng và tỷ lệ áp dụng dựa trên doanh thu căn cứ:
        - Nếu base_amount < min_amount: Trả về (0.0, 0.0)
        - Nếu flat: base_amount * (rate / 100.0)
        - Nếu tiered: Lũy tiến từng phần theo từng khung bậc doanh thu
        Returns: (commission_amount, applied_rate)
        """
        self.ensure_one()
        currency = self.currency_id or self.env.company.currency_id

        if base_amount <= 0.0 or base_amount < self.min_amount:
            return 0.0, 0.0

        if self.rule_type == 'flat':
            comm_amount = currency.round(base_amount * (self.rate / 100.0))
            return comm_amount, self.rate

        # Bậc lũy tiến từng phần (Tiered Marginal)
        tiers = self.tier_ids.sorted(key=lambda t: (t.sequence, t.amount_from))
        if not tiers:
            return 0.0, 0.0

        total_commission = 0.0
        for tier in tiers:
            if base_amount <= tier.amount_from:
                continue

            tier_to = tier.amount_to if tier.amount_to and tier.amount_to > 0.0 else float('inf')
            # Phần doanh thu nằm trong khung [tier.amount_from, tier_to]
            taxable_in_tier = min(base_amount, tier_to) - tier.amount_from
            if taxable_in_tier > 0.0:
                tier_commission = taxable_in_tier * (tier.rate / 100.0)
                total_commission += tier_commission

        total_commission = currency.round(total_commission)
        effective_rate = round((total_commission / base_amount) * 100.0, 2) if base_amount > 0 else 0.0
        return total_commission, effective_rate

    @api.model
    def find_applicable_rule(self, trigger_source, user=None, team=None, product=None, date=None):
        """
        Tìm quy tắc hoa hồng phù hợp nhất theo thứ tự ưu tiên:
        1. trigger_source khớp
        2. active == True
        3. Trong thời hạn hiệu lực (date_from <= date <= date_to)
        4. Khớp phạm vi: Product > User > Team > All
        5. Sequence nhỏ hơn (ưu tiên cao hơn)
        """
        date = date or fields.Date.context_today(self)
        domain = [
            ('active', '=', True),
            ('trigger_source', '=', trigger_source),
            '|', ('date_from', '=', False), ('date_from', '<=', date),
            '|', ('date_to', '=', False), ('date_to', '>=', date),
        ]
        rules = self.search(domain, order='sequence, id')

        # 1. Tìm quy tắc theo sản phẩm nếu có
        if product:
            prod_rule = rules.filtered(lambda r: r.apply_to == 'product' and product.id in r.product_ids.ids)
            if prod_rule:
                return prod_rule[0]

        # 2. Tìm quy tắc theo nhân viên
        if user:
            user_rule = rules.filtered(lambda r: r.apply_to == 'user' and user.id in r.user_ids.ids)
            if user_rule:
                return user_rule[0]

        # 3. Tìm quy tắc theo đội nhóm Sales
        if team:
            team_rule = rules.filtered(lambda r: r.apply_to == 'team' and team.id in r.team_ids.ids)
            if team_rule:
                return team_rule[0]

        # 4. Tìm quy tắc áp dụng chung
        all_rule = rules.filtered(lambda r: r.apply_to == 'all')
        if all_rule:
            return all_rule[0]

        return self.browse()


class SgtCommissionRuleTier(models.Model):
    _name = 'sgt.commission.rule.tier'
    _description = 'Bậc doanh thu hoa hồng lũy tiến'
    _order = 'sequence, amount_from'

    rule_id = fields.Many2one('sgt.commission.rule', string='Quy tắc hoa hồng',
                              required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(string='Thứ tự', default=10)
    amount_from = fields.Monetary(string='Doanh thu từ', required=True, default=0.0)
    amount_to = fields.Monetary(string='Doanh thu đến', default=0.0,
                                help='Để 0 hoặc trống nếu là bậc cao nhất (không giới hạn trên)')
    rate = fields.Float(string='Tỷ lệ hoa hồng (%)', required=True, default=0.0, digits=(16, 2))
    currency_id = fields.Many2one('res.currency', related='rule_id.currency_id')

    @api.constrains('rate', 'amount_from', 'amount_to')
    def _check_tier_values(self):
        for rec in self:
            if rec.rate < 0.0 or rec.rate > 100.0:
                raise ValidationError(_('Tỷ lệ hoa hồng trong bậc phải từ 0%% đến 100%%!'))
            if rec.amount_from < 0.0:
                raise ValidationError(_('Ngưỡng doanh thu từ không được âm!'))
            if rec.amount_to and rec.amount_to > 0.0 and rec.amount_to <= rec.amount_from:
                raise ValidationError(_('Ngưỡng doanh thu đến phải lớn hơn ngưỡng doanh thu từ!'))
