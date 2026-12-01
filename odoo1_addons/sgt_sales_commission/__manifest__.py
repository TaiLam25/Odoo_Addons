# -*- coding: utf-8 -*-
{
    'name': 'SGT Sales Commission Management',
    'version': '19.0.1.0.0',
    'category': 'Sales/Commission',
    'summary': 'Quản lý, tự động tính toán, duyệt và thanh toán hoa hồng Sales tích hợp CRM, Bán hàng và Kế toán',
    'description': """
TASK 26 - XÂY DỰNG ADDON COMMISSION QUẢN LÝ HOA HỒNG SALES TRÊN ODOO 19
========================================================================
- Quản lý quy tắc hoa hồng (Cố định, Bậc lũy tiến, theo Nhân viên/Đội Sales/Sản phẩm).
- Tự động tính hoa hồng từ Hóa đơn đã thanh toán (kể cả thanh toán từng phần), Đơn bán hàng xác nhận, hoặc Deal CRM Won.
- Cơ chế chống tính trùng tuyệt đối với ràng buộc Unique Code và kiểm tra idempotent.
- Quy trình duyệt và thanh toán chuẩn: Dự thảo (Draft) -> Đã duyệt (Approved) -> Đã thanh toán (Paid).
- Xử lý hoàn tiền, đảo hóa đơn và hủy đơn hàng với cơ chế điều chỉnh âm minh bạch (Audit Trail).
- Tích hợp bảo mật ACL và Record Rules cho Salesman, Sales Manager, Kế toán và Admin.
- Tích hợp trực tiếp bên trong ứng dụng Sales, tự động đồng bộ phân quyền phòng ban.
    """,
    'author': 'SGT Team',
    'website': 'https://sgt.vn',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'sale',
        'crm',
        'account',
        'sgt_odoo_department_access',
    ],
    'data': [
        'security/commission_security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'data/commission_cron.xml',
        'views/commission_rule_views.xml',
        'views/commission_views.xml',
        'views/sale_order_views.xml',
        'views/account_move_views.xml',
        'views/crm_lead_views.xml',
        'views/commission_menu.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
