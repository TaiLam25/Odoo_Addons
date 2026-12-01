# -*- coding: utf-8 -*-
{
    'name': 'SGT Lead Source Tracking',
    'version': '19.0.1.0.0',
    'category': 'Sales/CRM',
    'summary': 'Theo dõi nguồn khách hàng (Facebook, TikTok, Website, Event, HubSpot, Referral), đo lường hiệu quả, CAC & ROI',
    'description': """
Addon Theo Dõi Nguồn Khách Hàng (Task 27) cho Odoo 19
=====================================================
Tính năng chính:
* Theo dõi nguồn khách hàng (source) và chiến dịch (campaign) gắn với Lead/Deal trong Odoo CRM.
* Hỗ trợ các nguồn tiếp thị chuẩn: Facebook, TikTok, Website, Event, HubSpot, Referral và tùy biến.
* Đo lường và tổng hợp các chỉ số thực tế:
  - Số lượng Leads (leads)
  - Số lượng Deal thành công (won)
  - Doanh thu thực tế (revenue)
  - Tỷ lệ chuyển đổi (conversion_rate)
* Yêu cầu nâng cao:
  - Nhập và quản lý chi phí chiến dịch (campaign cost).
  - Tự động tính Chi phí thu hút khách hàng CAC (Customer Acquisition Cost = Cost / Won).
  - Tự động tính Tỷ suất sinh lời ROI (Return on Investment = ((Revenue - Cost) / Cost) * 100).
* Hệ thống báo cáo chuẩn Odoo 19:
  - Báo cáo Pivot đa chiều (Bảng tổng hợp theo Nguồn, Chiến dịch, Thời gian, Nhân viên).
  - Báo cáo Biểu đồ Graph (Bar, Line, Pie).
  - Dashboard tương tác OWL hiện đại với 6 KPI cards, 4 biểu đồ Chart.js, bảng phân tích chi tiết.
  - Bộ lọc linh hoạt theo Thời gian (presets & custom) và Salesperson.
* Tuân thủ 100% chuẩn giao diện backend Odoo 19, không sửa core, tương thích đa công ty.
    """,
    'author': 'Saigon Trade SGT',
    'website': 'https://saigontrade.vn',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'crm',
        'utm',
        'event',
        'web',
    ],
    'data': [
        'security/ir.model.access.csv',
        'security/lead_source_security.xml',
        'data/utm_source_data.xml',
        'views/crm_lead_views.xml',
        'views/utm_campaign_views.xml',
        'views/lead_source_report_views.xml',
        'views/dashboard_action.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            ('include', 'web.chartjs_lib'),
            'sgt_lead_source_tracking/static/src/scss/lead_source_dashboard.scss',
            'sgt_lead_source_tracking/static/src/xml/lead_source_dashboard.xml',
            'sgt_lead_source_tracking/static/src/js/lead_source_dashboard.js',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
