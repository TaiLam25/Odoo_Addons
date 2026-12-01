# -*- coding: utf-8 -*-
from datetime import timedelta
from odoo import api, fields, models


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    entered_stage_date = fields.Datetime(
        string='Thời điểm vào stage hiện tại',
        default=fields.Datetime.now,
        index=True,
        copy=False,
        help='Thời điểm gần nhất deal chuyển vào giai đoạn hiện tại.',
    )
    previous_stage_id = fields.Many2one(
        'crm.stage',
        string='Giai đoạn liền trước',
        copy=False,
    )
    previous_stage_entered_date = fields.Datetime(
        string='Thời điểm vào stage liền trước',
        copy=False,
    )
    stage_max_days = fields.Integer(
        string='Hạn định stage (ngày)',
        related='stage_id.max_days',
        store=True,
        readonly=True,
    )
    stage_age_days = fields.Integer(
        string='Số ngày ở stage',
        compute='_compute_stage_aging',
        store=True,
        aggregator='avg',
        help='Số ngày deal đã nằm tại giai đoạn hiện tại tính từ entered_stage_date.',
    )
    overdue_days = fields.Integer(
        string='Số ngày quá hạn',
        compute='_compute_stage_aging',
        store=True,
        aggregator='avg',
        help='Số ngày vượt quá thời hạn cho phép của giai đoạn.',
    )
    is_stage_overdue = fields.Boolean(
        string='Quá hạn stage',
        compute='_compute_stage_aging',
        store=True,
        index=True,
        help='Đánh dấu deal đã nằm tại stage vượt quá số ngày tối đa quy định.',
    )
    aging_bracket = fields.Selection([
        ('bracket_1', '0 - 7 ngày'),
        ('bracket_2', '8 - 14 ngày'),
        ('bracket_3', '15 - 30 ngày'),
        ('bracket_4', 'Trên 30 ngày'),
    ], string='Khoảng tuổi deal', compute='_compute_stage_aging', store=True, index=True)

    stage_status_label = fields.Char(
        string='Trạng thái SLA',
        compute='_compute_stage_aging',
        store=True,
    )

    @api.depends('stage_id', 'stage_id.max_days', 'stage_id.is_won', 'entered_stage_date', 'active')
    def _compute_stage_aging(self):
        now = fields.Datetime.now()
        for lead in self:
            is_closed = not lead.active or bool(lead.stage_id.is_won) or getattr(lead, 'won_status', False) in ('won', 'lost')
            
            entered = lead.entered_stage_date or lead.create_date or now
            delta = now - entered
            age_days = max(0, delta.days)
            lead.stage_age_days = age_days
            
            # Phân loại khoảng tuổi deal phục vụ Pivot/Graph
            if age_days <= 7:
                lead.aging_bracket = 'bracket_1'
            elif age_days <= 14:
                lead.aging_bracket = 'bracket_2'
            elif age_days <= 30:
                lead.aging_bracket = 'bracket_3'
            else:
                lead.aging_bracket = 'bracket_4'
            
            max_days = lead.stage_id.max_days if lead.stage_id else 0
            if is_closed or max_days <= 0:
                lead.is_stage_overdue = False
                lead.overdue_days = 0
                lead.stage_status_label = 'ĐÃ KẾT THÚC' if is_closed else 'TRONG HẠN'
            else:
                is_overdue = age_days > max_days
                lead.is_stage_overdue = is_overdue
                lead.overdue_days = max(0, age_days - max_days)
                lead.stage_status_label = 'QUÁ HẠN' if is_overdue else 'TRONG HẠN'

    @api.model_create_multi
    def create(self, vals_list):
        now = fields.Datetime.now()
        for vals in vals_list:
            if 'entered_stage_date' not in vals:
                vals['entered_stage_date'] = now
        return super(CrmLead, self).create(vals_list)

    def write(self, vals):
        if 'stage_id' in vals and vals['stage_id']:
            now = fields.Datetime.now()
            grace_period = timedelta(minutes=60)
            for lead in self:
                new_stage_id = vals['stage_id']
                if lead.stage_id.id != new_stage_id:
                    # Kiểm tra kéo nhầm rồi kéo về trong vòng 60 phút
                    if lead.previous_stage_id.id == new_stage_id and lead.previous_stage_entered_date:
                        time_away = now - (lead.entered_stage_date or now)
                        if time_away <= grace_period:
                            vals_lead = dict(vals)
                            vals_lead['entered_stage_date'] = lead.previous_stage_entered_date
                            vals_lead['previous_stage_id'] = False
                            vals_lead['previous_stage_entered_date'] = False
                            super(CrmLead, lead).write(vals_lead)
                            continue
                    
                    vals_lead = dict(vals)
                    vals_lead['previous_stage_id'] = lead.stage_id.id
                    vals_lead['previous_stage_entered_date'] = lead.entered_stage_date or lead.create_date or now
                    vals_lead['entered_stage_date'] = now
                    super(CrmLead, lead).write(vals_lead)
            return True
        return super(CrmLead, self).write(vals)

    @api.model
    def _cron_update_pipeline_aging_and_alert(self):
        """
        Scheduled action chạy định kỳ:
        1. Cập nhật lại số ngày ở stage và trạng thái quá hạn.
        2. Tự động tạo mail.activity cảnh báo cho Quản lý kinh doanh đối với deal quá hạn.
        """
        open_leads = self.search([
            ('active', '=', True),
            ('stage_id.is_won', '=', False),
        ])
        if not open_leads:
            return True

        # 1. Tính toán lại aging theo thời gian thực
        open_leads._compute_stage_aging()
        open_leads.flush_recordset([
            'stage_age_days',
            'overdue_days',
            'is_stage_overdue',
            'aging_bracket',
            'stage_status_label',
        ])

        # 2. Lọc danh sách deal quá hạn để cảnh báo
        overdue_leads = open_leads.filtered(lambda l: l.is_stage_overdue)
        if not overdue_leads:
            return True

        today_date = fields.Date.today()
        activity_type = (
            self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
            or self.env['mail.activity.type'].search([('category', '=', 'default')], limit=1)
            or self.env['mail.activity.type'].search([], limit=1)
        )
        lead_model_id = self.env['ir.model']._get_id('crm.lead')

        for lead in overdue_leads:
            manager = (
                lead.stage_id.alert_manager_id
                or (lead.team_id and lead.team_id.user_id)
                or lead.user_id
                or self.env.user
            )

            # Chống tạo trùng activity trong ngày
            existing_activity = self.env['mail.activity'].search([
                ('res_model', '=', 'crm.lead'),
                ('res_id', '=', lead.id),
                ('user_id', '=', manager.id),
                ('summary', '=like', '%[CẢNH BÁO QUÁ HẠN]%'),
                ('date_deadline', '>=', today_date),
            ], limit=1)

            if not existing_activity and activity_type:
                currency_symbol = lead.company_currency.symbol or 'VNĐ'
                activity_note = (
                    f"<b>CẢNH BÁO DEAL QUÁ HẠN TẠI GIAI ĐOẠN</b><br/>"
                    f"Tên Deal: <b>{lead.name}</b><br/>"
                    f"Giai đoạn hiện tại: <b>{lead.stage_id.name}</b><br/>"
                    f"Thời gian ở stage: <b>{lead.stage_age_days} ngày</b> (Quy định SLA: <b>{lead.stage_id.max_days} ngày</b>)<br/>"
                    f"Số ngày quá hạn: <b>{lead.overdue_days} ngày</b><br/>"
                    f"Người phụ trách: <b>{lead.user_id.name or 'Chưa phân công'}</b><br/>"
                    f"Doanh thu kỳ vọng: <b>{lead.expected_revenue:,.0f} {currency_symbol}</b><br/>"
                    f"Đề nghị Quản lý kiểm tra và đôn đốc tiến độ."
                )
                self.env['mail.activity'].create({
                    'activity_type_id': activity_type.id,
                    'res_model_id': lead_model_id,
                    'res_id': lead.id,
                    'user_id': manager.id,
                    'summary': f'[CẢNH BÁO QUÁ HẠN] Deal {lead.name} quá hạn {lead.overdue_days} ngày',
                    'note': activity_note,
                    'date_deadline': today_date,
                })

        return True
