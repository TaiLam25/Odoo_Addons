# -*- coding: utf-8 -*-
from odoo import models, fields, api, _


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    commission_ids = fields.One2many('sgt.commission', 'lead_id', string='Hoa hồng Sales')
    commission_count = fields.Integer(string='Số khoản hoa hồng', compute='_compute_commission_summary')
    commission_total = fields.Monetary(string='Tổng hoa hồng', compute='_compute_commission_summary',
                                       currency_field='company_currency')

    @api.depends('commission_ids', 'commission_ids.commission_amount', 'commission_ids.state')
    def _compute_commission_summary(self):
        for lead in self:
            active_comms = lead.commission_ids.filtered(lambda c: c.state != 'cancelled')
            lead.commission_count = len(active_comms)
            lead.commission_total = sum(active_comms.mapped('commission_amount'))

    def write(self, vals):
        res = super().write(vals)
        for lead in self:
            # Khi Deal chuyển sang trạng thái Thắng (probability = 100)
            if lead.probability == 100.0:
                lead._generate_lead_commissions()
            # Khi Deal bị đánh dấu Lost hoặc hủy
            elif 'probability' in vals and vals.get('probability') == 0.0:
                lead._handle_lost_commissions()
        return res

    def _generate_lead_commissions(self):
        """Tự động tính hoa hồng khi Cơ hội CRM chuyển sang Thắng (Deal Won)."""
        self.ensure_one()
        if not self.user_id:
            return

        Rule = self.env['sgt.commission.rule'].sudo()
        Commission = self.env['sgt.commission'].sudo()

        rule = Rule.find_applicable_rule(
            trigger_source='crm_won',
            user=self.user_id,
            team=self.team_id,
            date=fields.Date.context_today(self)
        )
        if not rule:
            return

        base_amount = self.expected_revenue or 0.0
        if base_amount <= 0.0 or base_amount < rule.min_amount:
            return

        unique_code = f"COMM_LEAD_{self.id}_RULE_{rule.id}"
        if Commission.search([('unique_code', '=', unique_code)], limit=1):
            return

        comm_amount, applied_rate = rule.compute_commission_amount(base_amount)
        if comm_amount <= 0.0:
            return

        Commission.create({
            'user_id': self.user_id.id,
            'team_id': self.team_id.id if self.team_id else False,
            'rule_id': rule.id,
            'trigger_source': 'crm_won',
            'lead_id': self.id,
            'currency_id': self.company_currency.id if self.company_currency else self.env.company.currency_id.id,
            'source_amount': base_amount,
            'partial_payment_ratio': 1.0,
            'commission_base_amount': base_amount,
            'rate': applied_rate,
            'commission_amount': comm_amount,
            'date': fields.Date.context_today(self),
            'state': 'draft',
            'unique_code': unique_code,
            'note': _('Tự động ghi nhận khi Cơ hội CRM %s đạt trạng thái Thắng (Won)') % self.name,
        })

    def _handle_lost_commissions(self):
        """Hủy hoặc điều chỉnh các khoản hoa hồng khi Deal bị chuyển sang Lost."""
        self.ensure_one()
        Commission = self.env['sgt.commission'].sudo()
        for comm in self.commission_ids:
            if comm.state == 'draft':
                comm.write({'state': 'cancelled', 'note': _('Tự động hủy do Deal %s bị đánh dấu Thất bại (Lost)') % self.name})
            elif comm.state in ('approved', 'paid'):
                adj_code = f"COMM_ADJ_LEAD_{self.id}_COMM_{comm.id}"
                if not Commission.search([('unique_code', '=', adj_code)], limit=1):
                    Commission.create({
                        'user_id': comm.user_id.id,
                        'team_id': comm.team_id.id if comm.team_id else False,
                        'rule_id': comm.rule_id.id if comm.rule_id else False,
                        'trigger_source': 'adjustment',
                        'lead_id': self.id,
                        'currency_id': comm.currency_id.id,
                        'source_amount': comm.source_amount,
                        'partial_payment_ratio': comm.partial_payment_ratio,
                        'commission_base_amount': comm.commission_base_amount,
                        'rate': comm.rate,
                        'commission_amount': -abs(comm.commission_amount),
                        'date': fields.Date.context_today(self),
                        'state': 'draft',
                        'unique_code': adj_code,
                        'note': _('Điều chỉnh giảm hoa hồng do Deal %s bị Lost sau khi đã duyệt/thanh toán (Khoản gốc %s)') % (self.name, comm.name),
                    })

    def action_view_commissions(self):
        """Smart button mở danh sách hoa hồng liên kết với Deal."""
        self.ensure_one()
        return {
            'name': _('Hoa hồng Deal %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'sgt.commission',
            'view_mode': 'list,form',
            'domain': [('lead_id', '=', self.id)],
            'context': {
                'default_lead_id': self.id,
                'default_user_id': self.user_id.id if self.user_id else False,
            },
        }
