# -*- coding: utf-8 -*-
{
    'name': 'SGT CRM Pipeline Export to Excel (XLSX)',
    'version': '19.0.1.0.0',
    'category': 'Sales/CRM',
    'summary': 'Cho phép Sales Manager xuất pipeline CRM ra file Excel với Sheet Summary KPI, Biểu đồ trực quan và bảng chi tiết',
    'description': """
Xuất CRM Pipeline Ra Excel Nâng Cao (SaigonTrade)
================================================
- Wizard chọn thời gian, đội ngũ bán hàng, nhân viên, giai đoạn, nguồn lead.
- Xuất file XLSX với định dạng header chuyên nghiệp chuẩn nhận diện thương hiệu SaigonTrade (#C0392B / #1A252F).
- Tự động định dạng tiền tệ (VND / USD), phân cách hàng nghìn, căn lề chuẩn xác.
- Dòng tổng cộng doanh số và số lượng ở cuối file với công thức SUM tự động.
- Tính năng nâng cao:
  + Sheet Summary tổng hợp KPI toàn diện (Tổng cơ hội, Doanh số kỳ vọng, Doanh số Won, Tỷ lệ thắng Win Rate).
  + Bảng phân tích đa chiều theo Giai đoạn (Stage) và theo Nhân viên phụ trách (Salesperson).
  + Tự động vẽ Biểu đồ hình cột (Column Chart) doanh thu theo giai đoạn và Biểu đồ Donut tỷ trọng cơ hội.
    """,
    'author': 'SaigonTrade',
    'website': 'https://saigontrade.vn',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'crm',
        'utm',
    ],
    'data': [
        'security/ir.model.access.csv',
        'wizard/crm_pipeline_excel_wizard_views.xml',
        'views/crm_lead_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
