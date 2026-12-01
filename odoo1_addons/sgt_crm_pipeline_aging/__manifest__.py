# -*- coding: utf-8 -*-
{
    'name': 'SGT CRM Sales Pipeline Aging Report',
    'version': '19.0.1.0.0',
    'category': 'Sales/CRM',
    'summary': 'Báo cáo tuổi thọ Deal trong Pipeline, phát hiện deal quá hạn SLA tại từng giai đoạn và cảnh báo tự động',
    'description': """
Báo cáo Tuổi Thọ Sales Pipeline (Task 29) cho Odoo 19
===================================================
Tính năng chính:
* Lưu vết thời điểm vào từng giai đoạn (entered_stage_date).
* Tính toán tuổi thọ deal (stage_age_days) tại stage hiện tại.
* Cấu hình số ngày tối đa cho phép (SLA max_days) theo từng Stage.
* Báo cáo đa chiều theo Giai đoạn và Nhân viên kinh doanh (Pivot View, Graph View, List View).
* Cảnh báo trực quan: Đổi màu đỏ cảnh báo trên List/Kanban khi deal quá hạn.
* Tính năng nâng cao: Scheduled Action hàng ngày tự động quét deal quá hạn và tạo mail.activity cảnh báo cho Quản lý kinh doanh (Sales Manager).
* Tuân thủ quy tắc giao diện chuẩn Odoo: Không icon, không chữ nghiêng, thông tin trọng yếu in đậm.
    """,
    'author': 'Saigon Trade SGT',
    'website': 'https://saigontrade.vn',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'crm',
        'mail',
    ],
    'data': [
        'data/ir_cron.xml',
        'views/crm_stage_views.xml',
        'views/crm_lead_views.xml',
        'views/crm_pipeline_aging_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
