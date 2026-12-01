# -*- coding: utf-8 -*-
import calendar
from datetime import date, datetime, time
from markupsafe import Markup
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError, AccessError


class SgtSalesKpi(models.Model):
    _name = 'sgt.sales.kpi'
    _description = 'Quản lý KPI Sales theo tháng'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'period desc, achievement_rate desc, id desc'

    name = fields.Char(
        string='Mã KPI',
        compute='_compute_name',
        store=True,
        readonly=True,
        index=True
    )
    user_id = fields.Many2one(
        'res.users',
        string='Nhân viên Sales',
        required=True,
        default=lambda self: self.env.user,
        tracking=True,
        index=True,
        domain="[('share', '=', False)]"
    )
    team_id = fields.Many2one(
        'crm.team',
        string='Nhóm Sales',
        compute='_compute_team_id',
        store=True,
        readonly=False,
        precompute=True,
        tracking=True,
        index=True
    )
    period_year = fields.Integer(
        string='Năm',
        required=True,
        default=lambda self: fields.Date.today().year,
        tracking=True
    )
    period_month = fields.Selection(
        selection=[
            ('01', 'Tháng 01'),
            ('02', 'Tháng 02'),
            ('03', 'Tháng 03'),
            ('04', 'Tháng 04'),
            ('05', 'Tháng 05'),
            ('06', 'Tháng 06'),
            ('07', 'Tháng 07'),
            ('08', 'Tháng 08'),
            ('09', 'Tháng 09'),
            ('10', 'Tháng 10'),
            ('11', 'Tháng 11'),
            ('12', 'Tháng 12'),
        ],
        string='Tháng',
        required=True,
        default=lambda self: fields.Date.today().strftime('%m'),
        tracking=True
    )
    period = fields.Char(
        string='Kỳ đánh giá (YYYY-MM)',
        compute='_compute_period',
        store=True,
        index=True,
        readonly=True
    )
    date_from = fields.Date(
        string='Từ ngày',
        compute='_compute_period',
        store=True,
        readonly=True,
        index=True
    )
    date_to = fields.Date(
        string='Đến ngày',
        compute='_compute_period',
        store=True,
        readonly=True,
        index=True
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Tiền tệ',
        default=lambda self: self.env.company.currency_id,
        required=True
    )
    company_id = fields.Many2one(
        'res.company',
        string='Công ty',
        default=lambda self: self.env.company,
        required=True,
        index=True
    )
    target_amount = fields.Monetary(
        string='Chỉ tiêu doanh số (Target)',
        required=True,
        default=0.0,
        currency_field='currency_id',
        tracking=True
    )
    kpi_source = fields.Selection(
        selection=[
            ('crm', 'Cơ hội CRM thành công (Won Stage)'),
            ('sale_order', 'Đơn hàng bán (Sales Order)'),
        ],
        string='Nguồn tính doanh số',
        default='crm',
        required=True,
        tracking=True,
        help='Chọn nguồn dữ liệu để tính doanh số: Từ cơ hội CRM chốt thành công (Won) hoặc Đơn hàng bán (Sales Order).'
    )
    actual_amount = fields.Monetary(
        string='Doanh số thực tế (Actual)',
        compute='_compute_sales_actual',
        store=True,
        currency_field='currency_id',
        tracking=True,
        readonly=True
    )
    remaining_amount = fields.Monetary(
        string='Doanh số còn thiếu (Gap)',
        compute='_compute_sales_actual',
        store=True,
        currency_field='currency_id',
        readonly=True
    )
    achievement_rate = fields.Float(
        string='Tỷ lệ hoàn thành (%)',
        compute='_compute_sales_actual',
        store=True,
        digits=(16, 2),
        readonly=True,
        aggregator=None
    )
    order_count = fields.Integer(
        string='Số đơn / cơ hội thành công',
        compute='_compute_sales_actual',
        store=True,
        readonly=True
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Nháp'),
            ('confirmed', 'Đang thực hiện'),
            ('done', 'Hoàn thành / Đóng kỳ'),
            ('cancel', 'Đã hủy'),
        ],
        string='Trạng thái',
        default='confirmed',
        tracking=True,
        index=True
    )
    is_alert = fields.Boolean(
        string='Cảnh báo chưa đạt 100%',
        compute='_compute_sales_actual',
        store=True,
        index=True
    )
    alert_state = fields.Selection(
        selection=[
            ('danger', 'Chưa đạt (< 80%)'),
            ('warning', 'Cần tăng tốc (80% - 99.9%)'),
            ('success', 'Đạt chỉ tiêu (100% - 120%)'),
            ('exceeded', 'Vượt chỉ tiêu (> 120%)'),
        ],
        string='Cảnh báo KPI',
        compute='_compute_sales_actual',
        store=True,
        index=True
    )
    forecast_amount = fields.Monetary(
        string='Dự báo cuối tháng (Forecast)',
        compute='_compute_forecast_and_ranking',
        store=True,
        currency_field='currency_id',
        readonly=True
    )
    forecast_rate = fields.Float(
        string='Tỷ lệ dự báo (%)',
        compute='_compute_forecast_and_ranking',
        store=True,
        digits=(16, 2),
        readonly=True
    )
    rank = fields.Integer(
        string='Hạng',
        compute='_compute_forecast_and_ranking',
        store=True,
        readonly=True
    )
    rank_display = fields.Char(
        string='Thứ hạng trong kỳ',
        compute='_compute_forecast_and_ranking',
        store=True,
        readonly=True
    )
    notes = fields.Text(string='Ghi chú / Đánh giá')

    # --- Hệ thống Cảnh báo sớm theo nhịp độ thời gian (Pacing & Early-Warning) ---
    days_total = fields.Integer(
        string='Tổng số ngày trong kỳ',
        compute='_compute_pacing_dynamic',
        compute_sudo=True
    )
    days_elapsed = fields.Integer(
        string='Số ngày đã qua',
        compute='_compute_pacing_dynamic',
        compute_sudo=True
    )
    days_remaining = fields.Integer(
        string='Số ngày còn lại',
        compute='_compute_pacing_dynamic',
        compute_sudo=True
    )
    expected_rate_today = fields.Float(
        string='Tiến độ kỳ vọng hôm nay (%)',
        compute='_compute_pacing_dynamic',
        compute_sudo=True,
        digits=(16, 1)
    )
    pacing_gap_rate = fields.Float(
        string='Độ lệch tiến độ (%)',
        compute='_compute_pacing_dynamic',
        compute_sudo=True,
        digits=(16, 1)
    )
    required_daily_amount = fields.Monetary(
        string='Doanh số cần chốt / ngày',
        compute='_compute_pacing_dynamic',
        compute_sudo=True,
        currency_field='currency_id'
    )
    pacing_status = fields.Selection(
        selection=[
            ('critical', 'Báo động đỏ (Nguy cơ rớt cao)'),
            ('behind', 'Chậm tiến độ (Cần tăng tốc)'),
            ('on_track', 'Đúng tiến độ'),
            ('ahead', 'Vượt tiến độ'),
        ],
        string='Mức độ rủi ro tiến độ',
        compute='_compute_pacing_status',
        compute_sudo=True,
        store=True,
        index=True
    )
    rescue_lead_count = fields.Integer(
        string='Số Deal mở có thể cứu KPI',
        compute='_compute_rescue_leads',
        compute_sudo=True
    )
    rescue_lead_revenue = fields.Monetary(
        string='Giá trị Pipeline mở',
        compute='_compute_rescue_leads',
        compute_sudo=True,
        currency_field='currency_id'
    )
    last_reminder_date = fields.Datetime(
        string='Thời điểm nhắc nhở gần nhất',
        readonly=True
    )

    _unique_user_period_company = models.Constraint(
        "UNIQUE (user_id, period, company_id)",
        "Mỗi nhân viên Sales chỉ được thiết lập một bản ghi KPI trong cùng kỳ đánh giá!"
    )

    @api.constrains('user_id', 'period', 'company_id')
    def _check_unique_user_period(self):
        for rec in self:
            domain = [
                ('user_id', '=', rec.user_id.id),
                ('period', '=', rec.period),
                ('company_id', '=', rec.company_id.id),
                ('id', '!=', rec.id),
            ]
            if self.search_count(domain) > 0:
                raise ValidationError(
                    _("Nhân viên '%s' đã có bản ghi KPI cho kỳ '%s'. Vui lòng không tạo trùng lặp!") %
                    (rec.user_id.name, rec.period)
                )

    @api.constrains('target_amount')
    def _check_target_amount(self):
        for rec in self:
            if rec.target_amount < 0:
                raise ValidationError(_("Chỉ tiêu doanh số không được là số âm!"))

    @api.depends('period_year', 'period_month')
    def _compute_period(self):
        for rec in self:
            year = rec.period_year or fields.Date.today().year
            month_str = rec.period_month or fields.Date.today().strftime('%m')
            try:
                month = int(month_str)
            except (ValueError, TypeError):
                month = 1
            rec.period = f"{year:04d}-{month:02d}"
            first_day = date(year, month, 1)
            last_day_num = calendar.monthrange(year, month)[1]
            last_day = date(year, month, last_day_num)
            rec.date_from = first_day
            rec.date_to = last_day

    @api.depends('period', 'user_id')
    def _compute_name(self):
        for rec in self:
            user_name = rec.user_id.name or _('Chưa chọn')
            period_str = rec.period or ''
            rec.name = f"KPI/{period_str}/{user_name}"

    @api.depends('user_id')
    def _compute_team_id(self):
        for rec in self:
            if rec.user_id and not rec.team_id:
                team = rec.user_id.sale_team_id
                if not team and hasattr(rec.user_id, 'crm_team_ids') and rec.user_id.crm_team_ids:
                    team = rec.user_id.crm_team_ids[0]
                if not team:
                    team = self.env['crm.team'].search([
                        ('member_ids', 'in', [rec.user_id.id])
                    ], limit=1)
                rec.team_id = team

    @api.depends('target_amount', 'user_id', 'date_from', 'date_to', 'company_id', 'currency_id', 'kpi_source')
    def _compute_sales_actual(self):
        SaleOrder = self.env['sale.order'].sudo()
        CrmLead = self.env['crm.lead'].sudo()
        for rec in self:
            if not rec.user_id or not rec.date_from or not rec.date_to:
                rec.actual_amount = 0.0
                rec.remaining_amount = rec.target_amount or 0.0
                rec.achievement_rate = 0.0
                rec.order_count = 0
                rec.is_alert = (rec.target_amount > 0 and rec.state != 'cancel')
                rec.alert_state = 'danger' if rec.target_amount > 0 else 'success'
                continue

            start_dt = datetime.combine(rec.date_from, time.min)
            end_dt = datetime.combine(rec.date_to, time.max)
            actual = 0.0

            if rec.kpi_source == 'crm':
                # Quy tắc tính theo Stage Won của CRM:
                # 1. Giai đoạn chốt thành công: stage_id.is_won = True
                # 2. Nhân viên phụ trách: user_id = rec.user_id
                # 3. Công ty: company_id = rec.company_id hoặc không giới hạn công ty
                # 4. Thời điểm chốt: date_closed (hoặc fallback date_deadline) nằm trong kỳ
                domain = [
                    ('stage_id.is_won', '=', True),
                    ('user_id', '=', rec.user_id.id),
                    '|', ('company_id', '=', False), ('company_id', '=', rec.company_id.id),
                    '|',
                    '&', ('date_closed', '>=', start_dt), ('date_closed', '<=', end_dt),
                    '&', ('date_closed', '=', False),
                    '&', ('date_deadline', '>=', rec.date_from), ('date_deadline', '<=', rec.date_to),
                ]
                leads = CrmLead.search(domain)
                rec.order_count = len(leads)

                for lead in leads:
                    rev = lead.expected_revenue or 0.0
                    lead_curr = getattr(lead, 'company_currency', False) or (lead.company_id.currency_id if lead.company_id else rec.currency_id)
                    if lead_curr and rec.currency_id and lead_curr != rec.currency_id:
                        lead_date = lead.date_closed.date() if lead.date_closed else (lead.date_deadline or fields.Date.today())
                        actual += lead_curr._convert(rev, rec.currency_id, rec.company_id, lead_date)
                    else:
                        actual += rev

            else:
                # Quy tắc tính theo Sales Order:
                domain = [
                    ('state', '=', 'sale'),
                    ('user_id', '=', rec.user_id.id),
                    ('company_id', '=', rec.company_id.id),
                    ('date_order', '>=', start_dt),
                    ('date_order', '<=', end_dt),
                ]
                orders = SaleOrder.search(domain)
                rec.order_count = len(orders)

                for order in orders:
                    if order.currency_id and rec.currency_id and order.currency_id != rec.currency_id:
                        order_date = order.date_order.date() if order.date_order else fields.Date.today()
                        actual += order.currency_id._convert(
                            order.amount_untaxed,
                            rec.currency_id,
                            rec.company_id,
                            order_date
                        )
                    else:
                        actual += order.amount_untaxed

            rec.actual_amount = round(actual, 2)
            target = rec.target_amount or 0.0
            rec.remaining_amount = max(0.0, round(target - actual, 2))

            # Tính tỷ lệ hoàn thành, xử lý an toàn khi target = 0
            if target > 0.0:
                rate = round((actual / target) * 100.0, 2)
            else:
                rate = 100.0 if actual > 0.0 else 0.0
            rec.achievement_rate = rate

            # Cảnh báo đối với KPI chưa đạt 100% (chỉ cảnh báo khi có chỉ tiêu target > 0)
            rec.is_alert = (rec.target_amount > 0 and rate < 100.0 and rec.state != 'cancel')
            if rec.target_amount <= 0:
                rec.alert_state = 'success'
            elif rate < 80.0:
                rec.alert_state = 'danger'
            elif rate < 100.0:
                rec.alert_state = 'warning'
            elif rate <= 120.0:
                rec.alert_state = 'success'
            else:
                rec.alert_state = 'exceeded'

    @api.depends('actual_amount', 'target_amount', 'date_from', 'date_to', 'period', 'company_id', 'state')
    def _compute_forecast_and_ranking(self):
        today = fields.Date.context_today(self)

        # 1. Tính dự báo doanh số cuối tháng (forecast_amount)
        for rec in self:
            if not rec.date_from or not rec.date_to:
                rec.forecast_amount = 0.0
                rec.forecast_rate = 0.0
                continue

            total_days = (rec.date_to - rec.date_from).days + 1
            if total_days <= 0:
                rec.forecast_amount = rec.actual_amount
                rec.forecast_rate = rec.achievement_rate
                continue

            if today < rec.date_from:
                # Tháng chưa bắt đầu
                rec.forecast_amount = 0.0
            elif today > rec.date_to:
                # Tháng đã kết thúc -> Dự báo chính là thực tế cuối cùng
                rec.forecast_amount = rec.actual_amount
            else:
                # Đang trong tháng đánh giá
                # Số ngày đã qua tính đến hôm nay
                elapsed_days = max(1, (today - rec.date_from).days + 1)
                if rec.actual_amount <= 0:
                    rec.forecast_amount = 0.0
                else:
                    daily_run_rate = rec.actual_amount / elapsed_days
                    rec.forecast_amount = round(daily_run_rate * total_days, 2)

            target = rec.target_amount or 0.0
            if target > 0:
                rec.forecast_rate = round((rec.forecast_amount / target) * 100.0, 2)
            else:
                rec.forecast_rate = 100.0 if rec.forecast_amount > 0 else 0.0

        # 2. Xếp hạng nhân viên trong cùng kỳ (ranking)
        # Gom nhóm theo (period, company_id) để xếp hạng công bằng và độc lập
        periods_companies = set((r.period, r.company_id.id) for r in self if r.period and r.company_id)
        for period, comp_id in periods_companies:
            all_kpis = self.env['sgt.sales.kpi'].sudo().search([
                ('period', '=', period),
                ('company_id', '=', comp_id),
                ('state', '!=', 'cancel'),
            ], order='achievement_rate desc, actual_amount desc, target_amount desc, id asc')

            total_kpi = len(all_kpis)
            current_rank = 1
            prev_rate = None
            prev_actual = None

            rank_map = {}
            for idx, kpi in enumerate(all_kpis):
                rate = kpi.achievement_rate
                actual = kpi.actual_amount

                if prev_rate is not None and rate == prev_rate and actual == prev_actual:
                    pass
                else:
                    current_rank = idx + 1

                prev_rate = rate
                prev_actual = actual
                rank_map[kpi.id] = (current_rank, total_kpi)

            # Kiểm tra xem có đồng hạng hay không
            for rec in self:
                if rec.period == period and rec.company_id.id == comp_id:
                    if rec.state == 'cancel':
                        rec.rank = 0
                        rec.rank_display = _('Đã hủy')
                    elif rec.id in rank_map:
                        r, tot = rank_map[rec.id]
                        rec.rank = r
                        # Xác định nếu có nhiều người cùng hạng r
                        tied = sum(1 for k in all_kpis if rank_map[k.id][0] == r) > 1
                        tie_str = _(' (Đồng hạng)') if tied else ''
                        rec.rank_display = f"#{r}{tie_str} / {tot}"
                    else:
                        rec.rank = 0
                        rec.rank_display = ''

    @api.depends('date_from', 'date_to', 'target_amount', 'actual_amount', 'achievement_rate', 'state')
    def _compute_pacing_status(self):
        today = fields.Date.today()
        for rec in self:
            if not rec.date_from or not rec.date_to or rec.state == 'cancel':
                rec.pacing_status = 'on_track'
                continue
            if rec.achievement_rate >= 100.0 or rec.target_amount <= 0:
                rec.pacing_status = 'ahead' if rec.achievement_rate > 115.0 else 'on_track'
                continue

            total_days = (rec.date_to - rec.date_from).days + 1
            if total_days <= 0:
                rec.pacing_status = 'on_track'
                continue

            if today < rec.date_from:
                rec.pacing_status = 'on_track'
            elif today > rec.date_to:
                rec.pacing_status = 'critical'
            else:
                elapsed = (today - rec.date_from).days + 1
                remaining = max(0, (rec.date_to - today).days)
                if remaining == 0:
                    rec.pacing_status = 'critical'
                else:
                    expected_rate = round((elapsed / total_days) * 100.0, 1) if total_days > 0 else 0.0
                    gap = rec.achievement_rate - expected_rate
                    if rec.achievement_rate >= expected_rate:
                        rec.pacing_status = 'ahead' if rec.achievement_rate > expected_rate + 15.0 else 'on_track'
                    elif rec.achievement_rate < expected_rate * 0.5 or gap < -30.0:
                        rec.pacing_status = 'critical'
                    else:
                        rec.pacing_status = 'behind'

    @api.depends('date_from', 'date_to', 'actual_amount', 'target_amount', 'remaining_amount', 'achievement_rate')
    def _compute_pacing_dynamic(self):
        today = fields.Date.today()
        for rec in self:
            if not rec.date_from or not rec.date_to:
                rec.days_total = 0
                rec.days_elapsed = 0
                rec.days_remaining = 0
                rec.expected_rate_today = 0.0
                rec.pacing_gap_rate = 0.0
                rec.required_daily_amount = 0.0
                continue

            total_days = (rec.date_to - rec.date_from).days + 1
            rec.days_total = total_days

            if today < rec.date_from:
                elapsed = 0
                remaining = total_days
            elif today > rec.date_to:
                elapsed = total_days
                remaining = 0
            else:
                elapsed = (today - rec.date_from).days + 1
                remaining = max(0, (rec.date_to - today).days)

            rec.days_elapsed = elapsed
            rec.days_remaining = remaining

            expected_rate = round((elapsed / total_days) * 100.0, 1) if total_days > 0 else 0.0
            rec.expected_rate_today = min(100.0, expected_rate)
            rec.pacing_gap_rate = round(rec.achievement_rate - rec.expected_rate_today, 1)

            if remaining > 0 and rec.remaining_amount > 0:
                rec.required_daily_amount = round(rec.remaining_amount / remaining, 2)
            else:
                rec.required_daily_amount = 0.0

    @api.depends('user_id', 'company_id')
    def _compute_rescue_leads(self):
        CrmLead = self.env['crm.lead'].sudo()
        for rec in self:
            if rec.user_id:
                open_domain = [
                    ('user_id', '=', rec.user_id.id),
                    ('stage_id.is_won', '=', False),
                    ('active', '=', True),
                    '|', ('company_id', '=', False), ('company_id', '=', rec.company_id.id),
                ]
                open_leads = CrmLead.search(open_domain)
                rec.rescue_lead_count = len(open_leads)
                rec.rescue_lead_revenue = sum(open_leads.mapped('expected_revenue'))
            else:
                rec.rescue_lead_count = 0
                rec.rescue_lead_revenue = 0.0

    def _compute_pacing_and_rescue(self):
        """Hàm tương thích ngược để làm mới tất cả các chỉ số cảnh báo tiến độ và cứu số"""
        self._compute_pacing_status()
        self._compute_pacing_dynamic()
        self._compute_rescue_leads()

    # --- Thao tác nút bấm (Actions) ---
    def action_confirm(self):
        for rec in self:
            rec.write({'state': 'confirmed'})
            rec._compute_sales_actual()
            rec._compute_forecast_and_ranking()
            rec._compute_pacing_and_rescue()

    def action_done(self):
        for rec in self:
            rec.write({'state': 'done'})
            rec._compute_sales_actual()
            rec._compute_forecast_and_ranking()
            rec._compute_pacing_and_rescue()

    def action_reset_draft(self):
        for rec in self:
            rec.write({'state': 'draft'})

    def action_cancel(self):
        for rec in self:
            rec.write({'state': 'cancel'})

    def action_refresh_kpi(self):
        self._compute_sales_actual()
        self._compute_forecast_and_ranking()
        self._compute_pacing_and_rescue()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Đồng bộ thành công!'),
                'message': _('Đã cập nhật doanh số thực tế, dự báo, xếp hạng và nhịp độ cảnh báo KPI.'),
                'type': 'success',
                'sticky': False,
            }
        }

    def action_send_pacing_reminder(self):
        """Gửi tin nhắn đốc thúc trực tiếp tới nhân viên qua Chatter / Odoo Discuss"""
        if not self.env.user.has_group('sales_team.group_sale_manager') and not self.env.is_admin():
            raise AccessError(_("Chỉ Quản lý Sales hoặc Quản trị viên mới có quyền gửi nhắc nhở / đốc thúc tiến độ KPI!"))
        self.ensure_one()
        if not self.user_id or not self.user_id.partner_id:
            raise UserError(_("Không tìm thấy thông tin liên hệ của nhân viên!"))

        body = Markup(
            "<p>🔔 <strong>NHẮC NHỞ TIẾN ĐỘ DOANH SỐ KPI KỲ {period}</strong></p>"
            "<ul>"
            "<li>👤 <strong>Nhân viên:</strong> {user}</li>"
            "<li>🎯 <strong>Chỉ tiêu (Target):</strong> {target}</li>"
            "<li>💰 <strong>Đã đạt (Actual):</strong> {actual} ({rate:.1f}%)</li>"
            "<li>⏳ <strong>Thời gian còn lại:</strong> {days} ngày (Còn thiếu: {remaining})</li>"
            "<li>⚡ <strong>Tốc độ cần chốt:</strong> <span style='color:red;font-weight:bold;'>{daily} / ngày</span></li>"
            "<li>🎯 <strong>Cơ hội mở trong CRM:</strong> {leads} deals tiềm năng (Tổng giá trị: {lead_rev})</li>"
            "</ul>"
            "<p>👉 <em>Hãy tập trung rà soát và đẩy nhanh các thương vụ tiềm năng để kịp về đích trong kỳ!</em></p>"
        ).format(
            period=self.period or '',
            user=self.user_id.name or '',
            target=f"{self.target_amount:,.0f} {self.currency_id.symbol or ''}",
            actual=f"{self.actual_amount:,.0f} {self.currency_id.symbol or ''}",
            rate=self.achievement_rate or 0.0,
            days=self.days_remaining or 0,
            remaining=f"{self.remaining_amount:,.0f} {self.currency_id.symbol or ''}",
            daily=f"{self.required_daily_amount:,.0f} {self.currency_id.symbol or ''}",
            leads=self.rescue_lead_count or 0,
            lead_rev=f"{self.rescue_lead_revenue:,.0f} {self.currency_id.symbol or ''}",
        )

        # 1. Gửi tin nhắn trực tiếp 1-1 vào Discuss Chat của nhân viên
        try:
            chat = self.env['discuss.channel']._get_or_create_chat(
                partners_to=[self.user_id.partner_id.id],
                pin=True
            )
            chat.message_post(
                body=body,
                message_type='comment',
                subtype_xmlid='mail.mt_comment'
            )
        except Exception:
            pass

        # 2. Ghi nhận nhật ký trao đổi vào Chatter của bản ghi KPI
        self.message_post(
            body=body,
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
            partner_ids=[self.user_id.partner_id.id]
        )
        self.write({'last_reminder_date': fields.Datetime.now()})

        # 3. Tạo hoạt động (Activity) nhắc nhở trên thanh thông báo đỉnh trang cho nhân viên
        try:
            act_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
            if act_type:
                existing_act = self.env['mail.activity'].sudo().search([
                    ('res_model', '=', 'sgt.sales.kpi'),
                    ('res_id', '=', self.id),
                    ('user_id', '=', self.user_id.id),
                    ('activity_type_id', '=', act_type.id),
                ], limit=1)
                if not existing_act:
                    self.activity_schedule(
                        activity_type_id=act_type.id,
                        summary=_('Đốc thúc tiến độ KPI: Cần chốt %s/ngày') % f"{self.required_daily_amount:,.0f} {self.currency_id.symbol or ''}",
                        note=Markup(_("Kỳ đánh giá %(period)s còn %(days)d ngày. Vui lòng rà soát %(leads)d deals mở trong CRM để chốt số kịp tiến độ!") % {
                            'period': self.period,
                            'days': self.days_remaining,
                            'leads': self.rescue_lead_count,
                        }),
                        user_id=self.user_id.id,
                    )
        except Exception:
            pass

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Đã gửi nhắc nhở thành công!'),
                'message': _('Đã gửi tin nhắn đốc thúc trực tiếp tới %s qua Discuss chat và cập nhật Chatter.') % self.user_id.name,
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            }
        }

    def action_batch_send_pacing_reminders(self):
        """Gửi nhắc nhở hàng loạt cho tất cả các KPI đang được chọn hoặc có nguy cơ"""
        if not self.env.user.has_group('sales_team.group_sale_manager') and not self.env.is_admin():
            raise AccessError(_("Chỉ Quản lý Sales hoặc Quản trị viên mới có quyền gửi nhắc nhở / đốc thúc tiến độ KPI hàng loạt!"))
        count = 0
        for rec in self:
            if rec.pacing_status in ('critical', 'behind') and rec.state == 'confirmed':
                rec.action_send_pacing_reminder()
                count += 1
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Đốc thúc hàng loạt hoàn tất!'),
                'message': _('Đã gửi tin nhắn đốc thúc tiến độ tới %d nhân viên có nguy cơ chậm tiến độ qua Discuss chat.') % count,
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            }
        }

    def action_view_rescue_leads(self):
        """Mở danh sách các cơ hội mở trong CRM của nhân viên để quản lý hỗ trợ chốt đơn"""
        self.ensure_one()
        domain = [
            ('user_id', '=', self.user_id.id),
            ('stage_id.is_won', '=', False),
            ('active', '=', True),
            '|', ('company_id', '=', False), ('company_id', '=', self.company_id.id),
        ]
        return {
            'name': _('Các cơ hội tiềm năng cứu KPI: %s') % self.user_id.name,
            'type': 'ir.actions.act_window',
            'res_model': 'crm.lead',
            'view_mode': 'list,form,kanban',
            'domain': domain,
            'context': {'default_user_id': self.user_id.id},
        }

    def action_view_sale_orders(self):
        self.ensure_one()
        start_dt = datetime.combine(self.date_from, time.min)
        end_dt = datetime.combine(self.date_to, time.max)
        if self.kpi_source == 'crm':
            domain = [
                ('stage_id.is_won', '=', True),
                ('user_id', '=', self.user_id.id),
                '|', ('company_id', '=', False), ('company_id', '=', self.company_id.id),
                '|',
                '&', ('date_closed', '>=', start_dt), ('date_closed', '<=', end_dt),
                '&', ('date_closed', '=', False),
                '&', ('date_deadline', '>=', self.date_from), ('date_deadline', '<=', self.date_to),
            ]
            return {
                'name': _('Cơ hội CRM thành công: %s') % self.name,
                'type': 'ir.actions.act_window',
                'res_model': 'crm.lead',
                'view_mode': 'list,form',
                'domain': domain,
                'context': {'create': False},
            }
        else:
            return {
                'name': _('Đơn hàng tính KPI: %s') % self.name,
                'type': 'ir.actions.act_window',
                'res_model': 'sale.order',
                'view_mode': 'list,form',
                'domain': [
                    ('state', '=', 'sale'),
                    ('user_id', '=', self.user_id.id),
                    ('company_id', '=', self.company_id.id),
                    ('date_order', '>=', start_dt),
                    ('date_order', '<=', end_dt),
                ],
                'context': {'create': False},
            }

    @api.model
    def cron_recompute_kpis(self):
        """Được gọi bởi cron định kỳ để làm mới số liệu các KPI đang hoạt động"""
        active_kpis = self.search([('state', '=', 'confirmed')])
        if active_kpis:
            active_kpis._compute_sales_actual()
            active_kpis._compute_forecast_and_ranking()
            active_kpis._compute_pacing_and_rescue()

    @api.model
    def get_dashboard_data(self, filters=None):
        """Trả về toàn bộ số liệu tổng hợp, dữ liệu 4 biểu đồ và bảng xếp hạng cho Dashboard Sales KPI"""
        filters = filters or {}
        today = fields.Date.today()
        current_year = today.year
        current_month = today.strftime('%m')
        current_period = f"{current_year:04d}-{current_month}"

        period = filters.get('period')
        if not period and period != 'all':
            period = current_period

        user_filter_id = filters.get('user_id')
        team_filter_id = filters.get('team_id')
        kpi_source = filters.get('kpi_source')

        is_manager = self.env.user.has_group('sales_team.group_sale_manager') or self.env.is_admin()

        # Build domain cho danh sách KPI kỳ được chọn
        domain = [('state', '!=', 'cancel')]
        if period and period != 'all':
            domain.append(('period', '=', period))

        if not is_manager:
            domain.append(('user_id', '=', self.env.user.id))
        else:
            if user_filter_id:
                try:
                    domain.append(('user_id', '=', int(user_filter_id)))
                except (ValueError, TypeError):
                    pass
            if team_filter_id:
                try:
                    domain.append(('team_id', '=', int(team_filter_id)))
                except (ValueError, TypeError):
                    pass

        if kpi_source and kpi_source in ('crm', 'sale'):
            domain.append(('kpi_source', '=', kpi_source))

        kpis = self.search(domain, order='achievement_rate desc, actual_amount desc, id asc')
        # Dùng sudo để tính toán chỉ số dynamic an toàn mà không kích hoạt chặn quyền write
        kpis = kpis.sudo()
        if kpis:
            kpis._compute_pacing_status()
            kpis._compute_pacing_dynamic()
            kpis._compute_rescue_leads()

        currency = self.env.company.currency_id
        curr_symbol = currency.symbol or 'VNĐ'
        curr_position = currency.position or 'after'

        total_target = sum(kpis.mapped('target_amount')) or 0.0
        total_actual = sum(kpis.mapped('actual_amount')) or 0.0
        total_remaining = sum(kpis.mapped('remaining_amount')) or 0.0
        total_forecast = sum(kpis.mapped('forecast_amount')) or 0.0
        total_required_daily = sum(kpis.mapped('required_daily_amount')) or 0.0
        total_rescue_deals = sum(kpis.mapped('rescue_lead_count')) or 0
        total_rescue_revenue = sum(kpis.mapped('rescue_lead_revenue')) or 0.0

        if total_target > 0:
            overall_rate = round((total_actual / total_target) * 100.0, 1)
            forecast_rate = round((total_forecast / total_target) * 100.0, 1)
        else:
            overall_rate = 100.0 if total_actual > 0 else 0.0
            forecast_rate = 100.0 if total_forecast > 0 else 0.0

        # Thống kê nhịp độ Pacing
        ahead_count = sum(1 for k in kpis if k.pacing_status == 'ahead')
        on_track_count = sum(1 for k in kpis if k.pacing_status == 'on_track')
        behind_count = sum(1 for k in kpis if k.pacing_status == 'behind')
        critical_count = sum(1 for k in kpis if k.pacing_status == 'critical')
        alert_count = sum(1 for k in kpis if k.is_alert)
        achieved_count = sum(1 for k in kpis if k.achievement_rate >= 100.0)

        # Leaderboard chi tiết
        pacing_labels = {
            'ahead': 'Vượt tiến độ (>115%)',
            'on_track': 'Đúng tiến độ',
            'behind': 'Chậm tiến độ',
            'critical': 'Nguy cơ cao (Báo động)',
        }
        leaderboard = []
        for idx, k in enumerate(kpis):
            leaderboard.append({
                'id': k.id,
                'user_id': k.user_id.id,
                'user_name': k.user_id.name or '',
                'team_name': k.team_id.name if k.team_id else 'Chưa gán',
                'period': k.period,
                'target_amount': k.target_amount,
                'actual_amount': k.actual_amount,
                'achievement_rate': round(k.achievement_rate, 1),
                'remaining_amount': k.remaining_amount,
                'forecast_amount': k.forecast_amount,
                'pacing_status': k.pacing_status or 'on_track',
                'pacing_label': pacing_labels.get(k.pacing_status, 'Đúng tiến độ'),
                'required_daily_amount': k.required_daily_amount,
                'days_remaining': k.days_remaining,
                'rescue_lead_count': k.rescue_lead_count,
                'rescue_lead_revenue': k.rescue_lead_revenue,
                'is_alert': k.is_alert,
                'state': k.state,
                'rank': idx + 1,
            })

        # Chart 1: So sánh Target vs Actual theo nhân viên
        sp_labels = [k.user_id.name for k in kpis]
        sp_targets = [k.target_amount for k in kpis]
        sp_actuals = [k.actual_amount for k in kpis]
        sp_rates = [round(k.achievement_rate, 1) for k in kpis]

        # Chart 2: Cơ cấu Phân loại Nhịp độ Tiến độ (Pacing Breakdown)
        pacing_chart = {
            'labels': ['Vượt tiến độ', 'Đúng tiến độ', 'Chậm tiến độ', 'Nguy cơ cao'],
            'data': [ahead_count, on_track_count, behind_count, critical_count],
            'colors': ['#10B981', '#3B82F6', '#F59E0B', '#EF4444'],
            'total': len(kpis),
        }

        # Chart 3: Xu hướng Doanh số & Target qua các tháng (Monthly Trend)
        trend_domain = [('state', '!=', 'cancel')]
        if not is_manager:
            trend_domain.append(('user_id', '=', self.env.user.id))
        elif user_filter_id:
            try:
                trend_domain.append(('user_id', '=', int(user_filter_id)))
            except (ValueError, TypeError):
                pass
        
        all_hist_kpis = self.search(trend_domain)
        monthly_map = {}
        for hk in all_hist_kpis:
            if not hk.period:
                continue
            if hk.period not in monthly_map:
                monthly_map[hk.period] = {'target': 0.0, 'actual': 0.0}
            monthly_map[hk.period]['target'] += hk.target_amount
            monthly_map[hk.period]['actual'] += hk.actual_amount

        # Sắp xếp các tháng theo thứ tự tăng dần thời gian (lấy tối đa 12 kỳ gần nhất)
        sorted_periods = sorted(monthly_map.keys())
        if len(sorted_periods) > 12:
            sorted_periods = sorted_periods[-12:]
        trend_labels = sorted_periods
        trend_targets = [monthly_map[p]['target'] for p in sorted_periods]
        trend_actuals = [monthly_map[p]['actual'] for p in sorted_periods]

        # Chart 4: Cơ cấu Đóng góp Doanh số theo Nhân viên
        contrib_kpis = [k for k in kpis if k.actual_amount > 0]
        contrib_labels = [k.user_id.name for k in contrib_kpis]
        contrib_data = [k.actual_amount for k in contrib_kpis]
        contrib_percentages = [
            round((k.actual_amount / total_actual * 100.0), 1) if total_actual > 0 else 0.0
            for k in contrib_kpis
        ]

        # Lấy danh sách Filter Options
        all_periods = self.search([]).mapped('period')
        distinct_periods = sorted(list(set(p for p in all_periods if p)), reverse=True)
        if current_period not in distinct_periods:
            distinct_periods.insert(0, current_period)

        salespeople = []
        teams = []
        if is_manager:
            users = self.env['res.users'].search([('share', '=', False)], order='name')
            salespeople = [{'id': u.id, 'name': u.name} for u in users]
            crm_teams = self.env['crm.team'].search([], order='name')
            teams = [{'id': t.id, 'name': t.name} for t in crm_teams]

        return {
            'is_manager': is_manager,
            'current_user_id': self.env.user.id,
            'current_user_name': self.env.user.name,
            'currency': {
                'symbol': curr_symbol,
                'position': curr_position,
            },
            'selected_period': period,
            'filter_options': {
                'periods': distinct_periods,
                'salespeople': salespeople,
                'teams': teams,
            },
            'kpis': {
                'total_target': total_target,
                'total_actual': total_actual,
                'overall_rate': overall_rate,
                'total_remaining': total_remaining,
                'total_forecast': total_forecast,
                'forecast_rate': forecast_rate,
                'total_required_daily': total_required_daily,
                'kpi_count': len(kpis),
                'achieved_count': achieved_count,
                'alert_count': alert_count,
                'pacing_stats': {
                    'ahead': ahead_count,
                    'on_track': on_track_count,
                    'behind': behind_count,
                    'critical': critical_count,
                },
                'rescue': {
                    'deal_count': total_rescue_deals,
                    'revenue': total_rescue_revenue,
                },
            },
            'charts': {
                'salesperson': {
                    'labels': sp_labels,
                    'targets': sp_targets,
                    'actuals': sp_actuals,
                    'rates': sp_rates,
                },
                'pacing': pacing_chart,
                'trend': {
                    'labels': trend_labels,
                    'targets': trend_targets,
                    'actuals': trend_actuals,
                },
                'contribution': {
                    'labels': contrib_labels,
                    'data': contrib_data,
                    'percentages': contrib_percentages,
                },
            },
            'leaderboard': leaderboard,
        }

    # --- Phân quyền bảo vệ tầng ORM/Server ---
    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group('sales_team.group_sale_manager') and not self.env.is_admin():
            raise AccessError(_("Chỉ Quản lý Sales hoặc Quản trị viên mới có quyền tạo chỉ tiêu KPI!"))
        for vals in vals_list:
            if not vals.get('team_id') and vals.get('user_id'):
                user = self.env['res.users'].browse(vals['user_id'])
                team = user.sale_team_id
                if not team and hasattr(user, 'crm_team_member_ids') and user.crm_team_member_ids:
                    team = user.crm_team_member_ids[0].crm_team_id
                if not team:
                    team = self.env['crm.team'].search([
                        '|', ('user_id', '=', user.id), ('member_ids', 'in', [user.id])
                    ], limit=1)
                if team:
                    vals['team_id'] = team.id
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.user.has_group('sales_team.group_sale_manager') and not self.env.is_admin():
            raise AccessError(_("Chỉ Quản lý Sales hoặc Quản trị viên mới có quyền chỉnh sửa chỉ tiêu KPI!"))

        for rec in self:
            if rec.state == 'done' and 'target_amount' in vals:
                raise UserError(_("Không thể thay đổi chỉ tiêu của KPI đã hoàn thành/đóng kỳ! Hãy mở lại trạng thái nếu cần sửa."))

        return super().write(vals)

    def unlink(self):
        if not self.env.user.has_group('sales_team.group_sale_manager') and not self.env.is_admin():
            raise AccessError(_("Chỉ Quản lý Sales hoặc Quản trị viên mới có quyền xóa bản ghi KPI!"))
        for rec in self:
            if rec.state == 'done':
                raise UserError(_("Không thể xóa bản ghi KPI đã hoàn thành/đóng kỳ!"))
        return super().unlink()
