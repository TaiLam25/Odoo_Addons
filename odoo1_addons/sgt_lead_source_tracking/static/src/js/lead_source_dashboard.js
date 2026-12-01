/** @odoo-module **/

import { Component, useState, onWillStart, onWillUnmount, useRef, useEffect } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { loadBundle } from "@web/core/assets";

export class LeadSourceDashboard extends Component {
    static template = "sgt_lead_source_tracking.LeadSourceDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        // Canvas references
        this.chartLeadsWon = useRef("chartLeadsWon");
        this.chartShare = useRef("chartShare");
        this.chartRevenue = useRef("chartRevenue");
        this.chartConvRate = useRef("chartConvRate");

        this.chartInstances = {};

        this.state = useState({
            isLoading: true,
            currency: { symbol: "VNĐ", position: "after" },
            filters: {
                date_preset: "this_month",
                date_from: "",
                date_to: "",
                user_id: "",
                source_id: "",
                campaign_id: "",
            },
            filterOptions: {
                salespeople: [],
                sources: [],
                campaigns: [],
                is_manager: false,
            },
            kpis: {
                total_leads: 0,
                won_deals: 0,
                total_revenue: 0,
                conversion_rate: 0,
                total_cost: 0,
                overall_cac: 0,
                overall_roi: 0,
            },
            sources_breakdown: [],
            campaigns_breakdown: [],
            charts: {
                bar_leads_won: { labels: [], leads: [], won: [] },
                doughnut_share: { labels: [], data: [] },
                bar_revenue: { labels: [], data: [] },
                bar_conversion_rate: { labels: [], data: [] },
            },
        });

        onWillStart(async () => {
            await loadBundle("web.chartjs_lib");
            await this.loadFilterOptions();
            await this.loadData();
        });

        useEffect(
            () => {
                if (!this.state.isLoading) {
                    this.renderCharts();
                }
            },
            () => [this.state.isLoading, this.state.kpis]
        );

        const handleVisibilityChange = () => {
            if (document.visibilityState === "visible") {
                this.loadData();
            }
        };
        document.addEventListener("visibilitychange", handleVisibilityChange);

        onWillUnmount(() => {
            document.removeEventListener("visibilitychange", handleVisibilityChange);
            this.destroyCharts();
        });
    }

    async loadFilterOptions() {
        try {
            const res = await this.orm.call("lead.source.dashboard", "get_filter_options", []);
            this.state.filterOptions = res;
            if (res.currency) {
                this.state.currency = res.currency;
            }
        } catch (error) {
            console.error("Lỗi tải bộ lọc:", error);
        }
    }

    async loadData() {
        this.state.isLoading = true;
        try {
            const data = await this.orm.call(
                "lead.source.dashboard",
                "get_dashboard_data",
                [this.state.filters]
            );
            this.state.kpis = data.kpis;
            this.state.sources_breakdown = data.sources_breakdown || [];
            this.state.campaigns_breakdown = data.campaigns_breakdown || [];
            this.state.charts = data.charts || {};
            if (data.currency) {
                this.state.currency = data.currency;
            }
        } catch (error) {
            console.error("Lỗi tải dữ liệu dashboard:", error);
            this.notification.add("Không thể tải dữ liệu phân tích nguồn Lead", {
                type: "danger",
            });
        } finally {
            this.state.isLoading = false;
        }
    }

    onPresetChange(ev) {
        const val = ev.target.value;
        this.state.filters.date_preset = val;
        if (val !== "custom") {
            this.loadData();
        }
    }

    onFilterChange() {
        this.loadData();
    }

    onResetFilters() {
        this.state.filters = {
            date_preset: "this_month",
            date_from: "",
            date_to: "",
            user_id: "",
            source_id: "",
            campaign_id: "",
        };
        this.loadData();
    }

    onOpenPivotReport() {
        this.action.doAction("sgt_lead_source_tracking.action_crm_lead_source_report");
    }

    onOpenCampaigns() {
        this.action.doAction("sgt_lead_source_tracking.action_utm_campaign_source_tracking");
    }

    onViewSourceLeads(sourceId) {
        const domain = sourceId ? [["source_id", "=", sourceId]] : [["source_id", "=", false]];
        this.action.doAction({
            name: "Danh sách Leads theo Nguồn",
            type: "ir.actions.act_window",
            res_model: "crm.lead",
            view_mode: "list,form",
            views: [[false, "list"], [false, "form"]],
            domain: domain,
            context: { default_source_id: sourceId || false },
        });
    }

    onViewCampaign(campaignId) {
        this.action.doAction({
            name: "Chi tiết Chiến dịch",
            type: "ir.actions.act_window",
            res_model: "utm.campaign",
            res_id: campaignId,
            view_mode: "form",
            views: [[false, "form"]],
        });
    }

    formatCurrency(amount) {
        const val = amount || 0;
        const formatted = new Intl.NumberFormat("vi-VN", {
            maximumFractionDigits: 0,
        }).format(val);
        if (this.state.currency.position === "before") {
            return `${this.state.currency.symbol} ${formatted}`;
        }
        return `${formatted} ${this.state.currency.symbol}`;
    }

    destroyCharts() {
        Object.keys(this.chartInstances).forEach((key) => {
            if (this.chartInstances[key]) {
                this.chartInstances[key].destroy();
                delete this.chartInstances[key];
            }
        });
    }

    renderCharts() {
        if (!window.Chart) return;
        this.destroyCharts();

        const chartColors = [
            "#017e84", "#28a745", "#17a2b8", "#ffc107",
            "#fd7e14", "#6f42c1", "#e83e8c", "#20c997",
        ];

        // 1. Chart Leads & Won
        if (this.chartLeadsWon.el) {
            const dataLeadsWon = this.state.charts.bar_leads_won || { labels: [], leads: [], won: [] };
            this.chartInstances.leadsWon = new window.Chart(this.chartLeadsWon.el, {
                type: "bar",
                data: {
                    labels: dataLeadsWon.labels,
                    datasets: [
                        {
                            label: "Tổng Leads",
                            data: dataLeadsWon.leads,
                            backgroundColor: "rgba(1, 126, 132, 0.6)",
                            borderColor: "#017e84",
                            borderWidth: 1,
                        },
                        {
                            label: "Deal Won",
                            data: dataLeadsWon.won,
                            backgroundColor: "rgba(40, 167, 69, 0.7)",
                            borderColor: "#28a745",
                            borderWidth: 1,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        y: { beginAtZero: true, ticks: { precision: 0 } },
                    },
                },
            });
        }

        // 2. Chart Share (Doughnut)
        if (this.chartShare.el) {
            const dataShare = this.state.charts.doughnut_share || { labels: [], data: [] };
            this.chartInstances.share = new window.Chart(this.chartShare.el, {
                type: "doughnut",
                data: {
                    labels: dataShare.labels,
                    datasets: [
                        {
                            data: dataShare.data,
                            backgroundColor: chartColors.slice(0, dataShare.labels.length),
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: "bottom" },
                    },
                },
            });
        }

        // 3. Chart Revenue
        if (this.chartRevenue.el) {
            const dataRev = this.state.charts.bar_revenue || { labels: [], data: [] };
            this.chartInstances.revenue = new window.Chart(this.chartRevenue.el, {
                type: "bar",
                data: {
                    labels: dataRev.labels,
                    datasets: [
                        {
                            label: `Doanh thu Won (${this.state.currency.symbol})`,
                            data: dataRev.data,
                            backgroundColor: "rgba(40, 167, 69, 0.6)",
                            borderColor: "#28a745",
                            borderWidth: 1,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        y: { beginAtZero: true },
                    },
                },
            });
        }

        // 4. Chart Conversion Rate
        if (this.chartConvRate.el) {
            const dataConv = this.state.charts.bar_conversion_rate || { labels: [], data: [] };
            this.chartInstances.convRate = new window.Chart(this.chartConvRate.el, {
                type: "bar",
                data: {
                    labels: dataConv.labels,
                    datasets: [
                        {
                            label: "Tỷ lệ chuyển đổi (%)",
                            data: dataConv.data,
                            backgroundColor: "rgba(253, 126, 20, 0.6)",
                            borderColor: "#fd7e14",
                            borderWidth: 1,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        y: { beginAtZero: true, max: 100 },
                    },
                },
            });
        }
    }
}

registry.category("actions").add("sgt_lead_source_dashboard", LeadSourceDashboard);
