{
    "name": "SGT Odoo Contact Sync",
    "version": "1.0.0",
    "category": "CRM",
    "summary": "Synchronize Contact from Odoo1 to Odoo2",
    "description": """
        Task 6 - Đồng bộ Contact Odoo1 → Odoo2

        Chức năng:
        - Tạo Contact từ CRM Lead
        - Update Contact Odoo1
        - Create/Update Contact Odoo2
        - Tìm Contact theo phone
        - Kết nối Odoo2 bằng XML-RPC
        - Không hard-code cấu hình remote
        - Lưu trạng thái đồng bộ
        - Retry khi sync lỗi
    """,
    "author": "SaigonTrade",
    "depends": [
        "crm",
        "contacts",
    ],
    "data": [
        "security/ir.model.access.csv",
        "wizard/create_custom_field_wizard_views.xml",
        "views/custom_field_sync_views.xml",
        "views/remote_odoo_views.xml",
        "views/crm_lead_views.xml",
    ],
    "installable": True,
    "application": True,
    "license": "LGPL-3",
}