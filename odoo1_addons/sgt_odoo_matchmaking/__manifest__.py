{
    "name": "SGT Odoo Matchmaking",
    "version": "1.0",
    "category": "Sales/CRM",
    "summary": "Quản lý Match Making kết nối giữa hai Contact / Doanh nghiệp (Task 19)",
    "description": """
Addon Match Making giữa hai Contact (Task 19)
=============================================
- Tạo và quản lý hồ sơ kết nối kinh doanh (Business Matching) giữa hai đối tác.
- Tự động định danh hồ sơ: MM{id} Company A Company B XSGT.
- Tự động điền email và số điện thoại của hai bên.
- Quản lý quy trình qua các Stage: New, Qualified, Proposition, Won.
- Hỗ trợ xem List, Form, Kanban kéo thả chuyển Stage.
- Smart Button trên form Contact hiển thị số lượng và danh sách hồ sơ liên quan.
    """,
    "author": "SGT",
    "depends": ["base", "contacts", "mail"],
    "data": [
        "security/matchmaking_security.xml",
        "security/ir.model.access.csv",
        "data/mm_stage_data.xml",
        "views/mm_stage_views.xml",
        "views/mm_lead_views.xml",
        "views/res_partner_views.xml",
        "views/mm_menus.xml",
    ],
    "demo": [
        "demo/mm_demo.xml",
    ],
    "installable": True,
    "application": True,
    "license": "LGPL-3",
}
