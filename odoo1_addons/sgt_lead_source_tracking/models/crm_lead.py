# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    # Trong Odoo 19, crm.lead đã kế thừa utm.mixin nên đã có sẵn:
    # - source_id: fields.Many2one('utm.source', string='Source')
    # - campaign_id: fields.Many2one('utm.campaign', string='Campaign')
    # - medium_id: fields.Many2one('utm.medium', string='Medium')
    # Chúng tôi không định nghĩa lại các trường này để tránh trùng lặp.

    # Bổ sung trường liên kết Sự kiện theo yêu cầu Task 27 (event)
    event_id = fields.Many2one(
        'event.event',
        string='Sự kiện (Event)',
        help='Sự kiện liên kết với cơ hội/Lead này (dành cho nguồn Event)',
        ondelete='set null',
        index=True,
    )

    def action_view_source_analytics(self):
        """Mở nhanh báo cáo phân tích theo nguồn của Lead hiện tại."""
        self.ensure_one()
        source_id = self.source_id.id if self.source_id else False
        domain = [('source_id', '=', source_id)] if source_id else []
        action = self.env.ref('sgt_lead_source_tracking.action_crm_lead_source_report').read()[0]
        action['domain'] = domain
        action['name'] = _('Phân tích Nguồn: %s') % (self.source_id.name if self.source_id else _('Chưa gắn nguồn'))
        return action
