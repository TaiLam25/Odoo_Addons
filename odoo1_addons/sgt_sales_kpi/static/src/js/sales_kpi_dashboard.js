/** @odoo-module **/

import { Component, useState, onWillStart, onWillUnmount, useRef, useEffect } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { loadBundle } from "@web/core/assets";

export class SalesKpiDashboard extends Component {
    static template = "sgt_sales_kpi.SalesKpiDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        // Canvas references cho 4 biểu đồ Chart.js
        this.chartSalesperson = useRef("chartSalesperson");
        this.chartPacing = useRef("chartPacing");
        this.chartTrend = useRef("chartTrend");
        this.chartContribution = useRef("chartContribution");

        this.chartInstances = {};

        this.state = useState({
            isLoading: true,
            isManager: false,
            selectedPeriodDisplay: "",
            currency: { symbol: "VNĐ", position: "after" },
            filters: {
                period: "",
                user_id: "",
                team_id: "",
                kpi_source: "",
            },
            filterOptions: {
                periods: [],
                salespeople: [],
                teams: [],
            },
            kpis: {
                total_target: 0,
                total_actual: 0,
                overall_rate: 0,
                total_remaining: 0,
                total_forecast: 0,
                forecast_rate: 0,
                total_required_daily: 0,
                kpi_count: 0,
                achieved_count: 0,
                alert_count: 0,
                pacing_stats: { ahead: 0, on_track: 0, behind: 0, critical: 0 },
                rescue: { deal_count: 0, revenue: 0 },
            },
            chartsData: {
                salesperson: { labels: [], targets: [], actuals: [], rates: [] },
                pacing: { labels: [], data: [], colors: [], total: 0 },
                trend: { labels: [], targets: [], actuals: [] },
                contribution: { labels: [], data: [], percentages: [] },
            },
            leaderboard: [],
        });

        onWillStart(async () => {
            await loadBundle("web.chartjs_lib");
            await this.loadDashboardData();
        });

        useEffect(
            () => {
                if (!this.state.isLoading && this.state.leaderboard.length > 0) {
                    this.renderAllCharts();
                }
            },
            () => [this.state.isLoading, this.state.filters.period, this.state.filters.user_id, this.state.filters.team_id, this.state.filters.kpi_source]
        );

        onWillUnmount(() => {
            this.destroyAllCharts();
        });
    }

    get rateClass() {
        const rate = this.state.kpis.overall_rate || 0;
        if (rate >= 100) return "rate-success";
        if (rate >= 70) return "rate-warning";
        return "rate-danger";
    }

    /**
     * Tải dữ liệu tổng hợp từ backend ORM (sgt.sales.kpi.get_dashboard_data)
     */
    async loadDashboardData() {
        this.state.isLoading = true;
        try {
            const data = await this.orm.call(
                "sgt.sales.kpi",
                "get_dashboard_data",
                [this.state.filters]
            );

            this.state.isManager = data.is_manager;
            this.state.currency = data.currency;
            this.state.filterOptions = data.filter_options;
            this.state.kpis = data.kpis;
            this.state.chartsData = data.charts;
            this.state.leaderboard = data.leaderboard;

            if (!this.state.filters.period) {
                this.state.filters.period = data.selected_period;
            }
            this.state.selectedPeriodDisplay = this.formatPeriod(this.state.filters.period);
        } catch (error) {
            console.error("Lỗi khi tải dữ liệu Sales KPI Dashboard:", error);
            this.notification.add("Không thể tải dữ liệu KPI Dashboard. Vui lòng thử lại!", {
                type: "danger",
            });
        } finally {
            this.state.isLoading = false;
        }
    }

    /**
     * Sự kiện thay đổi bộ lọc
     */
    async onFilterChange() {
        this.state.selectedPeriodDisplay = this.formatPeriod(this.state.filters.period);
        await this.loadDashboardData();
    }

    /**
     * Đặt lại bộ lọc mặc định
     */
    async resetFilters() {
        this.state.filters.period = "";
        this.state.filters.user_id = "";
        this.state.filters.team_id = "";
        this.state.filters.kpi_source = "";
        await this.loadDashboardData();
    }

    /**
     * Làm mới toàn bộ số liệu
     */
    async refreshDashboard() {
        await this.loadDashboardData();
        this.notification.add("Đã đồng bộ và làm mới dữ liệu Dashboard KPI thành công!", {
            type: "success",
        });
    }

    /**
     * Mở Wizard Thiết lập nhanh KPI
     */
    openBatchWizard() {
        this.action.doAction("sgt_sales_kpi.action_sgt_sales_kpi_batch_wizard");
    }

    /**
     * Mở Danh sách Cảnh báo KPI
     */
    openAlertView() {
        this.action.doAction("sgt_sales_kpi.action_sgt_sales_kpi_alerts");
    }

    /**
     * Mở Form chi tiết của 1 bản ghi KPI
     */
    openKpiRecord(kpiId) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "sgt.sales.kpi",
            res_id: kpiId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    /**
     * Mở danh sách các deals mở CRM để cứu số cho nhân viên
     */
    openRescueDeals(userId, userName) {
        this.action.doAction({
            name: `Các cơ hội tiềm năng cứu KPI: ${userName}`,
            type: "ir.actions.act_window",
            res_model: "crm.lead",
            view_mode: "list,form,kanban",
            domain: [
                ["user_id", "=", userId],
                ["stage_id.is_won", "=", false],
                ["active", "=", true],
            ],
            context: { default_user_id: userId },
            target: "current",
        });
    }

    /**
     * Gửi tin nhắn đốc thúc trực tiếp qua Discuss chat cho nhân viên
     */
    async sendReminder(kpiId, userName) {
        try {
            await this.orm.call("sgt.sales.kpi", "action_send_pacing_reminder", [[kpiId]]);
            this.notification.add(`Đã gửi tin nhắn đốc thúc trực tiếp tới ${userName} qua Discuss chat!`, {
                type: "success",
            });
            await this.loadDashboardData();
        } catch (error) {
            console.error("Lỗi gửi đốc thúc:", error);
            this.notification.add(error.message || "Không thể gửi tin nhắn đốc thúc!", {
                type: "danger",
            });
        }
    }

    /**
     * Format tiền tệ thân thiện
     */
    formatCurrency(amount) {
        if (amount === undefined || amount === null) return `0 ${this.state.currency.symbol}`;
        const num = Number(amount);
        const formatted = Math.round(num).toLocaleString("vi-VN");
        if (this.state.currency.position === "before") {
            return `${this.state.currency.symbol} ${formatted}`;
        }
        return `${formatted} ${this.state.currency.symbol}`;
    }

    /**
     * Format chuỗi hiển thị kỳ (YYYY-MM -> Tháng MM/YYYY)
     */
    formatPeriod(periodStr) {
        if (!periodStr || periodStr === "all") return "Tất cả các kỳ";
        const parts = periodStr.split("-");
        if (parts.length === 2) {
            return `Tháng ${parts[1]}/${parts[0]}`;
        }
        return periodStr;
    }

    getRankClass(rank) {
        if (rank === 1) return "rank-top1";
        if (rank === 2) return "rank-top2";
        if (rank === 3) return "rank-top3";
        return "";
    }

    getRateTextColor(rate) {
        if (rate >= 100) return "text-success";
        if (rate >= 70) return "text-warning";
        return "text-danger";
    }

    getProgressBarClass(rate) {
        if (rate >= 100) return "bg-success";
        if (rate >= 70) return "bg-warning";
        return "bg-danger";
    }

    /**
     * Hủy các instance biểu đồ cũ
     */
    destroyAllCharts() {
        Object.keys(this.chartInstances).forEach((key) => {
            if (this.chartInstances[key]) {
                this.chartInstances[key].destroy();
                this.chartInstances[key] = null;
            }
        });
    }

    /**
     * Dựng 4 biểu đồ bằng Chart.js
     */
    renderAllCharts() {
        requestAnimationFrame(() => {
            const Chart = window.Chart;
            if (!Chart) {
                console.warn("Thư viện Chart.js chưa được nạp trên window!");
                return;
            }

            this.destroyAllCharts();
            const self = this;
            const curSym = this.state.currency.symbol || "VNĐ";

            // 1. Biểu đồ 1: Target vs Actual theo Nhân Viên (Grouped Bar Chart)
            if (this.chartSalesperson.el) {
                const spData = this.state.chartsData.salesperson;
                this.chartInstances.salesperson = new Chart(this.chartSalesperson.el, {
                    type: "bar",
                    data: {
                        labels: spData.labels,
                        datasets: [
                            {
                                label: "Chỉ tiêu (Target)",
                                data: spData.targets,
                                backgroundColor: "#6B7280",
                                borderRadius: 4,
                            },
                            {
                                label: "Thực đạt (Actual)",
                                data: spData.actuals,
                                backgroundColor: "#C91D25",
                                borderRadius: 4,
                            },
                        ],
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        interaction: { intersect: false, mode: "index" },
                        plugins: {
                            legend: { position: "top", labels: { boxWidth: 14 } },
                            tooltip: {
                                callbacks: {
                                    label: function (ctx) {
                                        const val = ctx.raw || 0;
                                        return `${ctx.dataset.label}: ${self.formatCurrency(val)}`;
                                    },
                                    afterBody: function (items) {
                                        if (items.length >= 2) {
                                            const target = items[0].raw || 0;
                                            const actual = items[1].raw || 0;
                                            const rate = target > 0 ? ((actual / target) * 100).toFixed(1) : (actual > 0 ? 100 : 0);
                                            return `Tỷ lệ hoàn thành: ${rate}%`;
                                        }
                                        return "";
                                    },
                                },
                            },
                        },
                        scales: {
                            y: {
                                beginAtZero: true,
                                grid: { color: "rgba(0, 0, 0, 0.05)" },
                                ticks: {
                                    callback: function (val) {
                                        if (val >= 1000000) return (val / 1000000).toLocaleString() + " Tr";
                                        return val.toLocaleString();
                                    },
                                },
                            },
                            x: { grid: { display: false } },
                        },
                    },
                });
            }

            // 2. Biểu đồ 2: Cơ cấu Nhịp độ Tiến độ (Doughnut Chart)
            if (this.chartPacing.el) {
                const pacing = this.state.chartsData.pacing;
                const pacingBrandColors = ["#16A34A", "#2563EB", "#F59E0B", "#DC2626"];
                this.chartInstances.pacing = new Chart(this.chartPacing.el, {
                    type: "doughnut",
                    data: {
                        labels: pacing.labels,
                        datasets: [
                            {
                                data: pacing.data,
                                backgroundColor: pacingBrandColors,
                                borderWidth: 2,
                                borderColor: "#ffffff",
                            },
                        ],
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        cutout: "70%",
                        plugins: {
                            legend: { position: "bottom", labels: { boxWidth: 12 } },
                            tooltip: {
                                callbacks: {
                                    label: function (ctx) {
                                        const val = ctx.raw || 0;
                                        const total = pacing.total || 1;
                                        const pct = ((val / total) * 100).toFixed(1);
                                        return `${ctx.label}: ${val} người (${pct}%)`;
                                    },
                                },
                            },
                        },
                    },
                });
            }

            // 3. Biểu đồ 3: Xu hướng Doanh số & Chỉ tiêu qua các tháng (Line/Bar Chart)
            if (this.chartTrend.el) {
                const trend = this.state.chartsData.trend;
                const formattedTrendLabels = (trend.labels || []).map((p) => self.formatPeriod(p));
                this.chartInstances.trend = new Chart(this.chartTrend.el, {
                    type: "line",
                    data: {
                        labels: formattedTrendLabels,
                        datasets: [
                            {
                                label: "Chỉ tiêu (Target)",
                                data: trend.targets,
                                borderColor: "#9CA3AF",
                                backgroundColor: "rgba(156, 163, 175, 0.15)",
                                borderDash: [5, 5],
                                fill: false,
                                tension: 0.2,
                            },
                            {
                                label: "Thực đạt (Actual)",
                                data: trend.actuals,
                                borderColor: "#C91D25",
                                backgroundColor: "rgba(201, 29, 37, 0.08)",
                                fill: true,
                                tension: 0.3,
                                pointBackgroundColor: "#C91D25",
                                pointRadius: 4,
                            },
                        ],
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        interaction: { intersect: false, mode: "index" },
                        plugins: {
                            legend: { position: "top", labels: { boxWidth: 14 } },
                            tooltip: {
                                callbacks: {
                                    label: function (ctx) {
                                        const val = ctx.raw || 0;
                                        return `${ctx.dataset.label}: ${self.formatCurrency(val)}`;
                                    },
                                },
                            },
                        },
                        scales: {
                            y: {
                                beginAtZero: true,
                                grid: { color: "rgba(0, 0, 0, 0.05)" },
                                ticks: {
                                    callback: function (val) {
                                        if (val >= 1000000) return (val / 1000000).toLocaleString() + " Tr";
                                        return val.toLocaleString();
                                    },
                                },
                            },
                            x: { grid: { display: false } },
                        },
                    },
                });
            }

            // 4. Biểu đồ 4: Cơ cấu Tỷ trọng Đóng góp Doanh số (Doughnut Chart)
            if (this.chartContribution.el) {
                const contrib = this.state.chartsData.contribution;
                const palette = [
                    "#C91D25",
                    "#2563EB",
                    "#16A34A",
                    "#F59E0B",
                    "#8C0E14",
                    "#0D9488",
                    "#4F46E5",
                    "#6B7280",
                ];
                this.chartInstances.contribution = new Chart(this.chartContribution.el, {
                    type: "doughnut",
                    data: {
                        labels: contrib.labels.length > 0 ? contrib.labels : ["Chưa có doanh số"],
                        datasets: [
                            {
                                data: contrib.data.length > 0 ? contrib.data : [1],
                                backgroundColor: contrib.data.length > 0 ? palette.slice(0, contrib.data.length) : ["#e2e8f0"],
                                borderWidth: 2,
                                borderColor: "#ffffff",
                            },
                        ],
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        cutout: "65%",
                        plugins: {
                            legend: { position: "bottom", labels: { boxWidth: 12 } },
                            tooltip: {
                                callbacks: {
                                    label: function (ctx) {
                                        if (contrib.data.length === 0) return "Chưa có doanh số";
                                        const val = ctx.raw || 0;
                                        const pct = contrib.percentages[ctx.dataIndex] || 0;
                                        return `${ctx.label}: ${self.formatCurrency(val)} (${pct}%)`;
                                    },
                                },
                            },
                        },
                    },
                });
            }
        });
    }
}

// Đăng ký client action với category "actions"
registry.category("actions").add("sgt_sales_kpi.dashboard", SalesKpiDashboard);
