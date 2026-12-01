# -*- coding: utf-8 -*-
{
    'name': 'SaigonTrade - Chấm Điểm Cuộc Họp B2B (Meeting Quality Scoring)',
    'version': '19.0.1.0.0',
    'category': 'Sales/CRM',
    'summary': 'Chấm điểm tác phong và tuân thủ nhận diện thương hiệu trong các buổi họp B2B (Đồng phục, Thẻ đeo, Logo, Background)',
    'description': """
SaigonTrade - Hệ thống Chấm Điểm Cuộc Họp B2B (Meeting Quality & Compliance Audit)
==================================================================================
Tính năng nổi bật:
- Nhúng trực tiếp video cuộc họp (YouTube iframe hoặc HTML5 video player) trên giao diện Odoo.
- Tự động trích xuất snapshot / thumbnail từ video để làm bằng chứng đánh giá.
- Hệ thống chấm điểm 4 tiêu chuẩn nhận diện thương hiệu cốt lõi của SaigonTrade:
  1. Đồng phục công ty: Áo polo đỏ SGT, viền trắng cổ và tay áo, logo thêu ngực trái (25đ).
  2. Thẻ đeo nhân viên: Dây đeo thẻ đỏ SGT + thẻ ID nhân viên hiển thị trước ngực (25đ).
  3. Logo công ty: Logo SaigonTrade hiển thị rõ nét trên màn hình (25đ).
  4. Background công ty: Hình nền ảo (Virtual Background) tone đỏ skyline TP.HCM (Landmark 81, Bitexco) & logo SGT (25đ).
- Chấm điểm tự động bằng AI / Phân tích thị giác hoặc cho phép QC chấm thủ công có phản hồi.
- Tự động tính tổng điểm (0-100), phân hạng xếp loại (Xuất sắc, Đạt chuẩn, Cần cải thiện, Vi phạm).
- Hệ thống báo cáo đa chiều (Graph, Pivot, List) theo dõi tỷ lệ tuân thủ tác phong nhân sự.
    """,
    'author': 'SaigonTrade',
    'website': 'https://saigontrade.vn',
    'depends': [
        'base',
        'calendar',
        'crm',
        'hr',
        'mail',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'data/meeting_criteria_data.xml',
        'views/meeting_criteria_views.xml',
        'views/meeting_audit_views.xml',
        'views/meeting_menu_views.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
