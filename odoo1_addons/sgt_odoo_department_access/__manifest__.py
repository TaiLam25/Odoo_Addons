# -*- coding: utf-8 -*-
{
    "name": "SGT Odoo Department Access Control",
    "version": "19.0.1.0.0",
    "category": "Human Resources/Security",
    "summary": "Centralized Department Access Control for HR and Sales on Odoo 19",
    "description": """
SGT Odoo Department Access Control
===================================
Hệ thống quản lý phân quyền theo phòng ban & chức năng tập trung trên Odoo 19:
- Quản lý phân quyền chi tiết: Chọn User, Chọn Chức năng (Features / Apps), Chọn Tab nhỏ (Tabs / Submenus) được phép truy cập.
- Tự động nhận diện thông tin mặc định của User: Tên, Phòng ban, Chức vụ.
- Hỗ trợ Mẫu phân quyền theo Chức vụ (Job Role Templates) để gán quyền 1-click.
- Khả năng mở rộng vượt trội: Tự động quét và đồng bộ Chức năng/Tab mới khi cài thêm module hoặc tạo tab mới trong tương lai.
- Giao diện đồng nhất: Giữ nguyên giao diện đầy đủ như Admin cho mọi người dùng.
- Khi người dùng click vào chức năng hoặc tab không thuộc thẩm quyền, hệ thống hiển thị thông báo 'Bạn không có quyền' và ngăn chặn truy cập an toàn.
- Bảo vệ tuyệt đối tài khoản Admin gốc (Lock-out Prevention).
- Kiểm toán (Audit Log) đầy đủ mọi thao tác.
    """,
    "author": "SaigonTrade",
    "license": "LGPL-3",
    "depends": [
        "base",
        "web",
        "hr",
        "crm",
        "sgt_hrm",
    ],
    "data": [
        "security/access_security.xml",
        "security/ir.model.access.csv",
        "views/app_feature_views.xml",
        "views/department_policy_views.xml",
        "views/res_users_views.xml",
        "views/access_log_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "sgt_odoo_department_access/static/src/js/department_menu_guard.js",
        ],
    },
    "installable": True,
    "application": True,
    "auto_install": False,
    "post_init_hook": "post_init_hook",
}
