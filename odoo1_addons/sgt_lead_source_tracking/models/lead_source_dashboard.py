# -*- coding: utf-8 -*-
from datetime import datetime, date, timedelta, time
import logging
from odoo import api, fields, models, _
from odoo.tools import DEFAULT_SERVER_DATETIME_FORMAT, DEFAULT_SERVER_DATE_FORMAT

_logger = logging.getLogger(__name__)


class LeadSourceDashboard(models.TransientModel):
    _name = "lead.source.dashboard"
    _description = "Lead Source Tracking Dashboard Service"

    @api.model
    def get_filter_options(self):
        """Trả về danh sách các tùy chọn cho thanh bộ lọc: Salesperson, Source, Campaign, Currency."""
        Lead = self.env["crm.lead"].with_context(active_test=False)

        # 1. Salespeople: Người dùng có trong CRM Lead
        user_ids = Lead.search([("user_id", "!=", False)]).mapped("user_id.id")
        users = self.env["res.users"].browse(user_ids).exists().sorted(lambda u: u.name or "")
        salespeople = [{"id": u.id, "name": u.name} for u in users]

        # 2. Sources: Nguồn tiếp thị từ utm.source
        sources_recs = self.env["utm.source"].search([], order="name asc")
        sources = [{"id": s.id, "name": s.name} for s in sources_recs]

        # 3. Campaigns: Chiến dịch từ utm.campaign
        campaigns_recs = self.env["utm.campaign"].search([], order="name asc")
        campaigns = [{"id": c.id, "name": c.name} for c in campaigns_recs]

        # 4. Currency
        currency = self.env.company.currency_id
        currency_info = {
            "symbol": currency.symbol or "VNĐ",
            "position": currency.position or "after",
            "name": currency.name or "VND",
        }

        # 5. Phân quyền
        is_manager = (
            self.env.user.has_group("sales_team.group_sale_manager")
            or self.env.user.has_group("base.group_system")
        )

        return {
            "salespeople": salespeople,
            "sources": sources,
            "campaigns": campaigns,
            "currency": currency_info,
            "is_manager": is_manager,
            "current_user_id": self.env.user.id,
        }

    @api.model
    def _parse_date_filters(self, filters):
        """Tính toán khoảng ngày date_from và date_to từ bộ lọc hoặc preset."""
        preset = filters.get("date_preset") or "this_month"
        date_from_str = filters.get("date_from")
        date_to_str = filters.get("date_to")

        today = date.today()

        if preset == "today":
            start_date = today
            end_date = today
        elif preset == "this_week":
            start_date = today - timedelta(days=today.weekday())
            end_date = start_date + timedelta(days=6)
        elif preset == "this_month":
            start_date = today.replace(day=1)
            # Ngày cuối tháng
            next_month = today.replace(day=28) + timedelta(days=4)
            end_date = next_month - timedelta(days=next_month.day)
        elif preset == "last_month":
            first_day_this_month = today.replace(day=1)
            end_date = first_day_this_month - timedelta(days=1)
            start_date = end_date.replace(day=1)
        elif preset == "this_quarter":
            quarter = (today.month - 1) // 3
            start_date = date(today.year, 3 * quarter + 1, 1)
            end_month = 3 * quarter + 3
            next_m = date(today.year, end_month, 28) + timedelta(days=4)
            end_date = next_m - timedelta(days=next_m.day)
        elif preset == "this_year":
            start_date = date(today.year, 1, 1)
            end_date = date(today.year, 12, 31)
        elif preset == "custom":
            start_date = datetime.strptime(date_from_str, DEFAULT_SERVER_DATE_FORMAT).date() if date_from_str else None
            end_date = datetime.strptime(date_to_str, DEFAULT_SERVER_DATE_FORMAT).date() if date_to_str else None
        elif preset == "all":
            start_date = None
            end_date = None
        else:
            start_date = today.replace(day=1)
            next_month = today.replace(day=28) + timedelta(days=4)
            end_date = next_month - timedelta(days=next_month.day)

        dt_from = datetime.combine(start_date, time.min) if start_date else None
        dt_to = datetime.combine(end_date, time.max) if end_date else None

        return dt_from, dt_to, start_date, end_date

    @api.model
    def get_dashboard_data(self, filters=None):
        """
        Tổng hợp toàn bộ chỉ số theo yêu cầu Task 27:
        - source: nguồn khách hàng
        - campaign: chiến dịch
        - leads: số lượng Lead
        - won: số lượng Deal thành công
        - revenue: doanh thu thực tế
        - conversion_rate: tỷ lệ chuyển đổi
        - Yêu cầu nâng cao: cost, CAC, ROI khi có dữ liệu chi phí chiến dịch
        - Bộ lọc: thời gian và nhân viên kinh doanh
        """
        filters = filters or {}
        Lead = self.env["crm.lead"].with_context(active_test=False)
        Campaign = self.env["utm.campaign"]
        Source = self.env["utm.source"]

        preset = filters.get("date_preset") or "this_month"
        dt_from, dt_to, start_date, end_date = self._parse_date_filters(filters)

        # Xây dựng Domain lọc thực tế
        domain = []
        if dt_from:
            domain.append(("create_date", ">=", dt_from.strftime(DEFAULT_SERVER_DATETIME_FORMAT)))
        if dt_to:
            domain.append(("create_date", "<=", dt_to.strftime(DEFAULT_SERVER_DATETIME_FORMAT)))

        user_id = filters.get("user_id")
        if user_id:
            domain.append(("user_id", "=", int(user_id)))
        elif not self.env.user.has_group("sales_team.group_sale_manager") and not self.env.user.has_group("base.group_system"):
            # Nếu là Salesperson bình thường, áp dụng phân quyền theo cá nhân
            domain.append(("user_id", "=", self.env.user.id))

        campaign_filter_id = filters.get("campaign_id")
        if campaign_filter_id:
            domain.append(("campaign_id", "=", int(campaign_filter_id)))

        source_filter_id = filters.get("source_id")
        if source_filter_id:
            domain.append(("source_id", "=", int(source_filter_id)))

        # Lấy dữ liệu Leads thực tế
        leads = Lead.search(domain)
        won_leads = leads.filtered(lambda l: l.stage_id.is_won)

        total_leads = len(leads)
        won_deals = len(won_leads)
        total_revenue = sum(won_leads.mapped("expected_revenue"))
        conversion_rate = round((won_deals / total_leads * 100.0), 2) if total_leads > 0 else 0.0

        # Tính chi phí chiến dịch (Campaign Cost)
        # Nếu chọn campaign cụ thể: lấy cost của campaign đó
        # Nếu không chọn campaign cụ thể: lấy tổng cost của các campaign liên kết với tập leads được lọc
        linked_campaigns = leads.mapped("campaign_id")
        if campaign_filter_id:
            selected_camp = Campaign.browse(int(campaign_filter_id)).exists()
            total_cost = selected_camp.cost if selected_camp else 0.0
        else:
            total_cost = sum(linked_campaigns.mapped("cost"))

        # Tính CAC & ROI tổng thể
        # CAC = Cost / Won (nếu có khách Won và có chi phí)
        if total_cost > 0 and won_deals > 0:
            overall_cac = round(total_cost / won_deals, 2)
        else:
            overall_cac = 0.0

        # ROI = ((Revenue - Cost) / Cost) * 100
        if total_cost > 0:
            overall_roi = round(((total_revenue - total_cost) / total_cost) * 100.0, 2)
        else:
            overall_roi = 0.0

        # -------------------------------------------------------------
        # TỔNG HỢP THEO NGUỒN KHÁCH HÀNG (SOURCES BREAKDOWN)
        # Hỗ trợ Facebook, TikTok, Website, Event, HubSpot, Referral và tùy biến
        # -------------------------------------------------------------
        # Thu thập tất cả các source xuất hiện trong leads hoặc nằm trong danh mục utm.source chuẩn
        target_source_names = ["Facebook", "TikTok", "Website", "Event", "HubSpot", "Referral"]
        all_sources = Source.search([])
        source_map = {s.id: s.name for s in all_sources}

        # Gom nhóm leads theo source_id
        leads_by_source = {}
        for l in leads:
            s_id = l.source_id.id if l.source_id else None
            leads_by_source.setdefault(s_id, []).append(l)

        # Đảm bảo các nguồn chuẩn xuất hiện trong bảng phân tích ngay cả khi chưa có lead
        display_source_ids = set(leads_by_source.keys())
        for s in all_sources:
            if s.name in target_source_names:
                display_source_ids.add(s.id)

        sources_breakdown = []
        for s_id in display_source_ids:
            s_leads = leads_by_source.get(s_id, [])
            s_name = source_map.get(s_id, _("Chưa xác định / Trực tiếp")) if s_id else _("Chưa xác định / Trực tiếp")

            s_won_leads = [l for l in s_leads if l.stage_id.is_won]
            s_leads_cnt = len(s_leads)
            s_won_cnt = len(s_won_leads)
            s_revenue = sum(l.expected_revenue for l in s_won_leads)
            s_conv_rate = round((s_won_cnt / s_leads_cnt * 100.0), 2) if s_leads_cnt > 0 else 0.0

            # Chi phí gắn với nguồn qua các campaign của leads thuộc nguồn này
            s_campaigns = {l.campaign_id for l in s_leads if l.campaign_id}
            s_cost = sum(c.cost for c in s_campaigns)

            s_cac = round(s_cost / s_won_cnt, 2) if (s_cost > 0 and s_won_cnt > 0) else 0.0
            s_roi = round(((s_revenue - s_cost) / s_cost) * 100.0, 2) if s_cost > 0 else 0.0

            sources_breakdown.append({
                "source_id": s_id or 0,
                "source_name": s_name,
                "leads": s_leads_cnt,
                "won": s_won_cnt,
                "revenue": s_revenue,
                "conversion_rate": s_conv_rate,
                "cost": s_cost,
                "cac": s_cac,
                "roi": s_roi,
            })

        # Sắp xếp nguồn theo số Leads giảm dần
        sources_breakdown.sort(key=lambda x: (x["leads"], x["revenue"]), reverse=True)

        # -------------------------------------------------------------
        # TỔNG HỢP THEO CHIẾN DỊCH (CAMPAIGNS BREAKDOWN)
        # -------------------------------------------------------------
        campaigns_breakdown = []
        relevant_campaigns = linked_campaigns if linked_campaigns else Campaign.search([], limit=20)
        for camp in relevant_campaigns:
            c_leads = [l for l in leads if l.campaign_id.id == camp.id] if linked_campaigns else Lead.search([("campaign_id", "=", camp.id)])
            c_won = [l for l in c_leads if l.stage_id.is_won]

            c_leads_cnt = len(c_leads)
            c_won_cnt = len(c_won)
            c_revenue = sum(l.expected_revenue for l in c_won)
            c_conv_rate = round((c_won_cnt / c_leads_cnt * 100.0), 2) if c_leads_cnt > 0 else 0.0
            c_cost = camp.cost or 0.0
            c_cac = round(c_cost / c_won_cnt, 2) if (c_cost > 0 and c_won_cnt > 0) else 0.0
            c_roi = round(((c_revenue - c_cost) / c_cost) * 100.0, 2) if c_cost > 0 else 0.0

            campaigns_breakdown.append({
                "campaign_id": camp.id,
                "campaign_name": camp.name,
                "cost": c_cost,
                "leads": c_leads_cnt,
                "won": c_won_cnt,
                "revenue": c_revenue,
                "conversion_rate": c_conv_rate,
                "cac": c_cac,
                "roi": c_roi,
            })

        campaigns_breakdown.sort(key=lambda x: (x["revenue"], x["won"]), reverse=True)

        # -------------------------------------------------------------
        # DỮ LIỆU BIỂU ĐỒ (CHARTS DATA)
        # -------------------------------------------------------------
        chart_sources = [s for s in sources_breakdown if s["leads"] > 0][:8]
        if not chart_sources:
            chart_sources = sources_breakdown[:6]

        chart_labels = [s["source_name"] for s in chart_sources]
        chart_leads_data = [s["leads"] for s in chart_sources]
        chart_won_data = [s["won"] for s in chart_sources]
        chart_revenue_data = [s["revenue"] for s in chart_sources]
        chart_conv_data = [s["conversion_rate"] for s in chart_sources]

        # Biểu đồ chiến dịch: Top 6 campaign theo doanh thu hoặc chi phí
        top_camps = campaigns_breakdown[:6]
        camp_labels = [c["campaign_name"] for c in top_camps]
        camp_cost_data = [c["cost"] for c in top_camps]
        camp_rev_data = [c["revenue"] for c in top_camps]

        currency = self.env.company.currency_id
        currency_info = {
            "symbol": currency.symbol or "VNĐ",
            "position": currency.position or "after",
            "name": currency.name or "VND",
        }

        return {
            "kpis": {
                "total_leads": total_leads,
                "won_deals": won_deals,
                "total_revenue": total_revenue,
                "conversion_rate": conversion_rate,
                "total_cost": total_cost,
                "overall_cac": overall_cac,
                "overall_roi": overall_roi,
            },
            "sources_breakdown": sources_breakdown,
            "campaigns_breakdown": campaigns_breakdown,
            "charts": {
                "bar_leads_won": {
                    "labels": chart_labels,
                    "leads": chart_leads_data,
                    "won": chart_won_data,
                },
                "doughnut_share": {
                    "labels": chart_labels,
                    "data": chart_leads_data,
                },
                "bar_revenue": {
                    "labels": chart_labels,
                    "data": chart_revenue_data,
                },
                "bar_conversion_rate": {
                    "labels": chart_labels,
                    "data": chart_conv_data,
                },
                "campaign_roi": {
                    "labels": camp_labels,
                    "cost": camp_cost_data,
                    "revenue": camp_rev_data,
                },
            },
            "period": {
                "date_from": start_date.strftime(DEFAULT_SERVER_DATE_FORMAT) if start_date else "",
                "date_to": end_date.strftime(DEFAULT_SERVER_DATE_FORMAT) if end_date else "",
                "preset": preset,
            },
            "currency": currency_info,
        }
