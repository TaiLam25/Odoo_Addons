# -*- coding: utf-8 -*-
from odoo import api, fields, models, tools


class CrmLeadSourceReport(models.Model):
    _name = "crm.lead.source.report"
    _description = "Báo cáo Phân tích Nguồn & Chiến dịch Lead"
    _auto = False
    _order = "date_create desc"

    lead_id = fields.Many2one("crm.lead", string="Lead / Cơ hội", readonly=True)
    name = fields.Char(string="Tên Cơ hội", readonly=True)
    source_id = fields.Many2one("utm.source", string="Nguồn (Source)", readonly=True)
    campaign_id = fields.Many2one("utm.campaign", string="Chiến dịch (Campaign)", readonly=True)
    medium_id = fields.Many2one("utm.medium", string="Kênh (Medium)", readonly=True)
    user_id = fields.Many2one("res.users", string="Nhân viên kinh doanh", readonly=True)
    team_id = fields.Many2one("crm.team", string="Nhóm bán hàng", readonly=True)
    company_id = fields.Many2one("res.company", string="Công ty", readonly=True)
    stage_id = fields.Many2one("crm.stage", string="Giai đoạn (Stage)", readonly=True)
    event_id = fields.Many2one("event.event", string="Sự kiện (Event)", readonly=True)
    date_create = fields.Datetime(string="Thời gian tạo", readonly=True)
    date_closed = fields.Datetime(string="Thời gian đóng", readonly=True)
    is_won = fields.Boolean(string="Đã thành công (Won)", readonly=True)
    is_lost = fields.Boolean(string="Đã thất bại (Lost)", readonly=True)

    # Measures cho Pivot và Graph View
    lead_count = fields.Integer(string="Số lượng Leads", readonly=True)
    won_count = fields.Integer(string="Số Deal Won", readonly=True)
    lost_count = fields.Integer(string="Số Deal Lost", readonly=True)
    expected_revenue = fields.Monetary(
        string="Doanh thu dự kiến",
        readonly=True,
        currency_field="currency_id",
    )
    won_revenue = fields.Monetary(
        string="Doanh thu Won (Revenue)",
        readonly=True,
        currency_field="currency_id",
    )
    campaign_cost = fields.Monetary(
        string="Chi phí chiến dịch (Cost)",
        readonly=True,
        currency_field="currency_id",
    )
    currency_id = fields.Many2one("res.currency", string="Tiền tệ", readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)

        # Kiểm tra an toàn xem cột event_id đã tồn tại trong crm_lead hay chưa
        self.env.cr.execute("""
            SELECT column_name
            FROM information_schema.columns
            WHERE table_name = 'crm_lead' AND column_name = 'event_id'
        """)
        has_event_id = bool(self.env.cr.fetchone())
        event_col = "lead.event_id AS event_id," if has_event_id else "NULL::int AS event_id,"

        # Kiểm tra an toàn xem cột cost đã tồn tại trong utm_campaign hay chưa
        self.env.cr.execute("""
            SELECT column_name
            FROM information_schema.columns
            WHERE table_name = 'utm_campaign' AND column_name = 'cost'
        """)
        has_cost = bool(self.env.cr.fetchone())
        cost_col = "COALESCE(camp.cost, 0.0) AS campaign_cost," if has_cost else "0.0::numeric AS campaign_cost,"

        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                SELECT
                    lead.id AS id,
                    lead.id AS lead_id,
                    lead.name AS name,
                    lead.source_id AS source_id,
                    lead.campaign_id AS campaign_id,
                    lead.medium_id AS medium_id,
                    lead.user_id AS user_id,
                    lead.team_id AS team_id,
                    lead.company_id AS company_id,
                    lead.stage_id AS stage_id,
                    {event_col}
                    lead.create_date AS date_create,
                    lead.date_closed AS date_closed,
                    COALESCE(stage.is_won, FALSE) AS is_won,
                    CASE
                        WHEN lead.active IS FALSE AND COALESCE(stage.is_won, FALSE) IS FALSE THEN TRUE
                        ELSE FALSE
                    END AS is_lost,
                    1 AS lead_count,
                    CASE WHEN COALESCE(stage.is_won, FALSE) IS TRUE THEN 1 ELSE 0 END AS won_count,
                    CASE WHEN lead.active IS FALSE AND COALESCE(stage.is_won, FALSE) IS FALSE THEN 1 ELSE 0 END AS lost_count,
                    COALESCE(lead.expected_revenue, 0.0) AS expected_revenue,
                    CASE
                        WHEN COALESCE(stage.is_won, FALSE) IS TRUE THEN COALESCE(lead.expected_revenue, 0.0)
                        ELSE 0.0
                    END AS won_revenue,
                    {cost_col}
                    comp.currency_id AS currency_id
                FROM crm_lead lead
                LEFT JOIN crm_stage stage ON (lead.stage_id = stage.id)
                LEFT JOIN utm_campaign camp ON (lead.campaign_id = camp.id)
                LEFT JOIN res_company comp ON (lead.company_id = comp.id)
            )
        """)
