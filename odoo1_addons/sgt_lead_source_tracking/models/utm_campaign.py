# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class UtmCampaign(models.Model):
    _inherit = 'utm.campaign'

    cost = fields.Monetary(
        string='Chi phí chiến dịch (Cost)',
        currency_field='currency_id',
        default=0.0,
        help='Tổng chi phí đầu tư cho chiến dịch tiếp thị. Dùng để tính CAC và ROI.',
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Tiền tệ',
        help='Tiền tệ ghi nhận chi phí và doanh thu',
    )
    lead_count = fields.Integer(
        string='Số lượng Leads',
        compute='_compute_campaign_metrics',
        help='Tổng số Leads liên kết với chiến dịch này',
    )
    won_count = fields.Integer(
        string='Số Deal Won',
        compute='_compute_campaign_metrics',
        help='Số lượng cơ hội thành công thuộc chiến dịch',
    )
    won_revenue = fields.Monetary(
        string='Doanh thu Won (Revenue)',
        currency_field='currency_id',
        compute='_compute_campaign_metrics',
        help='Tổng doanh thu thực tế từ các Deal Won của chiến dịch',
    )
    conversion_rate = fields.Float(
        string='Tỷ lệ chuyển đổi (%)',
        compute='_compute_campaign_metrics',
        digits=(16, 2),
        help='Tỷ lệ chuyển đổi = (Số Deal Won / Số Leads) * 100',
    )
    cac = fields.Monetary(
        string='CAC (Chi phí/Khách Won)',
        currency_field='currency_id',
        compute='_compute_campaign_metrics',
        help='Customer Acquisition Cost: Chi phí chiến dịch / Số Deal Won. Chỉ tính khi có Deal Won.',
    )
    roi = fields.Float(
        string='ROI (%)',
        compute='_compute_campaign_metrics',
        digits=(16, 2),
        help='Return on Investment: ((Doanh thu Won - Chi phí) / Chi phí) * 100. Chỉ tính khi Chi phí > 0.',
    )

    def _compute_campaign_metrics(self):
        Lead = self.env['crm.lead'].with_context(active_test=False)
        for campaign in self:
            leads = Lead.search([('campaign_id', '=', campaign.id)])
            won_leads = leads.filtered(lambda l: l.stage_id.is_won)

            lead_cnt = len(leads)
            won_cnt = len(won_leads)
            revenue = sum(won_leads.mapped('expected_revenue'))

            campaign.lead_count = lead_cnt
            campaign.won_count = won_cnt
            campaign.won_revenue = revenue
            campaign.conversion_rate = round((won_cnt / lead_cnt * 100.0), 2) if lead_cnt > 0 else 0.0

            # CAC = cost / won_count
            if campaign.cost > 0 and won_cnt > 0:
                campaign.cac = campaign.cost / won_cnt
            else:
                campaign.cac = 0.0

            # ROI = ((revenue - cost) / cost) * 100
            if campaign.cost > 0:
                campaign.roi = round(((revenue - campaign.cost) / campaign.cost) * 100.0, 2)
            else:
                campaign.roi = 0.0

    def action_view_campaign_leads(self):
        """Mở danh sách Leads liên kết với Campaign này."""
        self.ensure_one()
        action = self.env.ref('crm.crm_lead_all_leads').read()[0]
        action['domain'] = [('campaign_id', '=', self.id)]
        action['context'] = {'default_campaign_id': self.id}
        action['name'] = _('Leads của Chiến dịch: %s') % self.name
        return action

    def action_view_campaign_won_deals(self):
        """Mở danh sách Deal Won của Campaign này."""
        self.ensure_one()
        action = self.env.ref('crm.crm_lead_all_leads').read()[0]
        action['domain'] = [('campaign_id', '=', self.id), ('stage_id.is_won', '=', True)]
        action['context'] = {'default_campaign_id': self.id}
        action['name'] = _('Deal Won của Chiến dịch: %s') % self.name
        return action
