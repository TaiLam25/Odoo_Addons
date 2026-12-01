# -*- coding: utf-8 -*-
{
    'name': 'SGT Sales KPI Management',
    'version': '19.0.1.0.0',
    'category': 'Sales/Sales',
    'summary': 'Quản lý KPI Sales theo tháng, tự động tính doanh số thực tế, dự báo và xếp hạng nhân viên trên Odoo 19',
    'description': """
Addon Quản lý KPI Sales theo tháng cho Odoo 19 (Task 25)
======================================================
Tính năng chính:
- Thiết lập và quản lý chỉ tiêu doanh số (target_amount) theo từng tháng cho nhân viên Sales và nhóm Sales.
- Tự động tính toán doanh số thực tế (actual_amount) từ các đơn hàng bán (sale.order) đã xác nhận (state='sale') trong kỳ đánh giá.
- Loại trừ báo giá nháp (draft), báo giá đã gửi (sent) và đơn hàng đã hủy (cancel).
- Tự động tính tỷ lệ hoàn thành (achievement_rate) và phần doanh số còn thiếu (remaining_amount).
- Cảnh báo trực quan cho KPI chưa đạt 100% với hệ thống phân loại (danger, warning, success, exceeded).
- Dự báo doanh số cuối tháng (forecast_amount) theo tốc độ bán hàng thực tế và số ngày đã qua trong tháng.
- Xếp hạng nhân viên (ranking) theo tỷ lệ hoàn thành trong cùng kỳ đánh giá, xử lý trường hợp đồng hạng.
- Phân tích đa chiều với List, Form, Search, Pivot và Graph View.
- Phân quyền chặt chẽ theo ACL và Record Rules của Odoo: Salesperson chỉ xem KPI cá nhân, Sales Manager quản lý toàn bộ.
    """,
    'author': 'Saigon Trade SGT',
    'website': 'https://saigontrade.vn',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'web',
        'crm',
        'sale',
        'sales_team',
        'mail',
    ],
    'data': [
        'security/ir.model.access.csv',
        'security/sgt_sales_kpi_security.xml',
        'data/cron_data.xml',
        'wizard/kpi_batch_wizard_views.xml',
        'views/sales_kpi_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            ('include', 'web.chartjs_lib'),
            'sgt_sales_kpi/static/src/scss/sales_kpi_dashboard.scss',
            'sgt_sales_kpi/static/src/xml/sales_kpi_dashboard.xml',
            'sgt_sales_kpi/static/src/js/sales_kpi_dashboard.js',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}
