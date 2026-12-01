# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from datetime import date
from dateutil.relativedelta import relativedelta


class SgtSalesKpiBatchWizard(models.TransientModel):
    _name = 'sgt.sales.kpi.batch.wizard'
    _description = 'Thiết lập nhanh KPI Sales theo tháng'

    def _default_year(self):
        today = fields.Date.today()
        # Nếu đang ở 10 ngày cuối tháng thì gợi ý tháng tiếp theo
        target_date = today + relativedelta(months=1) if today.day > 20 else today
        return target_date.year

    def _default_month(self):
        today = fields.Date.today()
        target_date = today + relativedelta(months=1) if today.day > 20 else today
        return f"{target_date.month:02d}"

    period_year = fields.Integer(
        string='Năm đánh giá',
        default=_default_year,
        required=True
    )
    period_month = fields.Selection(
        selection=[
            ('01', 'Tháng 01'), ('02', 'Tháng 02'), ('03', 'Tháng 03'),
            ('04', 'Tháng 04'), ('05', 'Tháng 05'), ('06', 'Tháng 06'),
            ('07', 'Tháng 07'), ('08', 'Tháng 08'), ('09', 'Tháng 09'),
            ('10', 'Tháng 10'), ('11', 'Tháng 11'), ('12', 'Tháng 12'),
        ],
        string='Tháng đánh giá',
        default=_default_month,
        required=True
    )
    period = fields.Char(
        string='Kỳ đánh giá (YYYY-MM)',
        compute='_compute_period',
        store=True
    )
    company_id = fields.Many2one(
        'res.company',
        string='Công ty',
        default=lambda self: self.env.company,
        required=True
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Tiền tệ',
        default=lambda self: self.env.company.currency_id,
        required=True
    )
    kpi_source = fields.Selection(
        selection=[
            ('crm', 'Cơ hội CRM thành công (Won Stage)'),
            ('sale_order', 'Đơn hàng bán (Sales Order)'),
        ],
        string='Nguồn tính doanh số',
        default='crm',
        required=True
    )
    team_id = fields.Many2one(
        'crm.team',
        string='Lọc theo nhóm Sales',
        help='Chọn nhóm Sales để lọc nhanh nhân viên thuộc nhóm đó.'
    )
    user_filter_ids = fields.Many2many(
        'res.users',
        'kpi_batch_wizard_user_filter_rel',
        'wizard_id',
        'user_id',
        string='Chọn cụ thể nhân viên',
        domain=[('share', '=', False)],
        help='Để trống để áp dụng cho tất cả nhân viên phù hợp theo bộ lọc nhóm.'
    )
    only_without_kpi = fields.Boolean(
        string='Chỉ lấy nhân viên chưa có KPI trong kỳ này',
        default=True,
        help='Bật tùy chọn này để loại trừ những nhân viên đã được thiết lập KPI trong kỳ đã chọn, tránh tạo trùng lặp.'
    )
    default_target = fields.Monetary(
        string='Chỉ tiêu mẫu (áp dụng hàng loạt)',
        currency_field='currency_id',
        default=50000000.0,
        help='Mức chỉ tiêu doanh số mặc định sẽ điền vào danh sách nhân viên bên dưới.'
    )
    line_ids = fields.One2many(
        'sgt.sales.kpi.batch.wizard.line',
        'wizard_id',
        string='Danh sách nhân viên & Chỉ tiêu'
    )
    total_employees = fields.Integer(
        string='Tổng số nhân viên',
        compute='_compute_summary'
    )
    total_target = fields.Monetary(
        string='Tổng chỉ tiêu phân bổ',
        currency_field='currency_id',
        compute='_compute_summary'
    )

    @api.depends('period_year', 'period_month')
    def _compute_period(self):
        for rec in self:
            year = rec.period_year or fields.Date.today().year
            month = rec.period_month or '01'
            rec.period = f"{year:04d}-{month}"

    @api.depends('line_ids.target_amount')
    def _compute_summary(self):
        for rec in self:
            rec.total_employees = len(rec.line_ids)
            rec.total_target = sum(rec.line_ids.mapped('target_amount'))

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        active_model = self.env.context.get('active_model')
        active_ids = self.env.context.get('active_ids')

        # Nếu mở từ danh sách bản ghi KPI được chọn trong List View
        if active_model == 'sgt.sales.kpi' and active_ids:
            kpis = self.env['sgt.sales.kpi'].browse(active_ids)
            first_kpi = kpis[0]
            res['period_year'] = first_kpi.period_year
            res['period_month'] = first_kpi.period_month
            res['kpi_source'] = first_kpi.kpi_source
            res['company_id'] = first_kpi.company_id.id
            lines = []
            for k in kpis:
                lines.append((0, 0, {
                    'user_id': k.user_id.id,
                    'team_id': k.team_id.id if k.team_id else False,
                    'target_amount': k.target_amount,
                    'existing_kpi_id': k.id,
                    'action_type': 'update',
                    'notes': _('Đang cập nhật chỉ tiêu cho KPI hiện tại'),
                }))
            res['line_ids'] = lines
            res['only_without_kpi'] = False
        return res

    def action_load_employees(self):
        """Lọc và nạp danh sách nhân viên vào bảng wizard dựa trên bộ lọc"""
        self.ensure_one()
        User = self.env['res.users'].sudo()
        Kpi = self.env['sgt.sales.kpi'].sudo()

        # 1. Xác định tập nhân viên
        if self.user_filter_ids:
            users = self.user_filter_ids
        elif self.team_id:
            users = self.team_id.member_ids
            if not users:
                users = User.search([
                    ('sale_team_id', '=', self.team_id.id),
                    ('share', '=', False),
                    ('active', '=', True)
                ])
        else:
            # Lấy tất cả nhân viên thuộc nhóm bán hàng hoặc nhân viên nội bộ
            group_salesman = self.env.ref('sales_team.group_sale_salesman', raise_if_not_found=False)
            group_mgr = self.env.ref('sales_team.group_sale_manager', raise_if_not_found=False)
            domain = [('share', '=', False), ('active', '=', True)]
            if group_salesman and group_mgr:
                domain.append('|')
                domain.append(('group_ids', 'in', [group_salesman.id]))
                domain.append(('group_ids', 'in', [group_mgr.id]))
            users = User.search(domain)

        # 2. Kiểm tra KPI đã tồn tại trong kỳ
        period = self.period
        existing_kpis = Kpi.search([
            ('period', '=', period),
            ('company_id', '=', self.company_id.id),
            ('user_id', 'in', users.ids)
        ])
        existing_kpi_by_user = {k.user_id.id: k for k in existing_kpis}

        lines = []
        for user in users:
            kpi = existing_kpi_by_user.get(user.id)
            if self.only_without_kpi and kpi:
                continue

            # Xác định nhóm Sales
            team = user.sale_team_id
            if not team and hasattr(user, 'crm_team_ids') and user.crm_team_ids:
                team = user.crm_team_ids[0]
            if not team:
                team = self.env['crm.team'].search([('member_ids', 'in', [user.id])], limit=1)

            target = kpi.target_amount if kpi else self.default_target
            action_type = 'update' if kpi else 'create'
            notes = _('Đã có KPI trong kỳ') if kpi else _('Chưa có KPI (Sẽ tạo mới)')

            lines.append((0, 0, {
                'user_id': user.id,
                'team_id': team.id if team else False,
                'target_amount': target,
                'existing_kpi_id': kpi.id if kpi else False,
                'action_type': action_type,
                'notes': notes,
            }))

        self.line_ids.unlink()
        self.write({'line_ids': lines})

        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_apply_default_target(self):
        """Áp dụng mức chỉ tiêu mẫu cho toàn bộ nhân viên trong bảng"""
        self.ensure_one()
        for line in self.line_ids:
            line.target_amount = self.default_target
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_confirm_batch(self):
        """Tiến hành tạo và cập nhật hàng loạt KPI Sales"""
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("Danh sách nhân viên đang trống! Vui lòng chọn nhóm hoặc bấm 'Lọc & Nạp nhân viên'."))

        Kpi = self.env['sgt.sales.kpi'].sudo()
        created_kpis = Kpi.browse()
        updated_kpis = Kpi.browse()

        for line in self.line_ids:
            if line.action_type == 'skip':
                continue

            if line.existing_kpi_id:
                # Cập nhật KPI hiện có
                line.existing_kpi_id.write({
                    'target_amount': line.target_amount,
                    'kpi_source': self.kpi_source,
                    'team_id': line.team_id.id if line.team_id else line.existing_kpi_id.team_id.id,
                })
                updated_kpis |= line.existing_kpi_id
            else:
                # Kiểm tra lại tránh trùng lặp
                dup = Kpi.search([
                    ('user_id', '=', line.user_id.id),
                    ('period', '=', self.period),
                    ('company_id', '=', self.company_id.id),
                ], limit=1)

                if dup:
                    dup.write({
                        'target_amount': line.target_amount,
                        'kpi_source': self.kpi_source,
                        'team_id': line.team_id.id if line.team_id else dup.team_id.id,
                    })
                    updated_kpis |= dup
                else:
                    new_kpi = Kpi.create({
                        'user_id': line.user_id.id,
                        'team_id': line.team_id.id if line.team_id else False,
                        'period_year': self.period_year,
                        'period_month': self.period_month,
                        'target_amount': line.target_amount,
                        'kpi_source': self.kpi_source,
                        'company_id': self.company_id.id,
                        'currency_id': self.currency_id.id,
                        'state': 'confirmed',
                    })
                    created_kpis |= new_kpi

        all_affected = created_kpis | updated_kpis
        if all_affected:
            all_affected._compute_sales_actual()
            all_affected._compute_forecast_and_ranking()

        msg = _("Đã thiết lập thành công KPI kỳ %s: Tạo mới %d nhân viên, Cập nhật %d nhân viên.") % (
            self.period, len(created_kpis), len(updated_kpis)
        )

        return {
            'name': _('Quản lý KPI Sales - Kỳ %s') % self.period,
            'type': 'ir.actions.act_window',
            'res_model': 'sgt.sales.kpi',
            'view_mode': 'list,form,pivot,graph',
            'domain': [('period', '=', self.period)],
            'context': {
                'search_default_group_team': 1,
            },
            'params': {
                'title': _('Thiết lập KPI thành công!'),
                'message': msg,
                'type': 'success',
                'sticky': False,
            }
        }


class SgtSalesKpiBatchWizardLine(models.TransientModel):
    _name = 'sgt.sales.kpi.batch.wizard.line'
    _description = 'Chi tiết thiết lập chỉ tiêu theo nhân viên'

    wizard_id = fields.Many2one(
        'sgt.sales.kpi.batch.wizard',
        string='Wizard',
        required=True,
        ondelete='cascade'
    )
    user_id = fields.Many2one(
        'res.users',
        string='Nhân viên Sales',
        required=True
    )
    team_id = fields.Many2one(
        'crm.team',
        string='Nhóm Sales'
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='wizard_id.currency_id'
    )
    target_amount = fields.Monetary(
        string='Chỉ tiêu (Target)',
        required=True,
        default=0.0
    )
    existing_kpi_id = fields.Many2one(
        'sgt.sales.kpi',
        string='KPI hiện tại'
    )
    action_type = fields.Selection(
        selection=[
            ('create', 'Tạo mới'),
            ('update', 'Cập nhật'),
            ('skip', 'Bỏ qua'),
        ],
        string='Thao tác',
        default='create',
        required=True
    )
    notes = fields.Char(string='Trạng thái / Ghi chú')
