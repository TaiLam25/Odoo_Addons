{
    "name": "SGT Odoo Task 9 - Batch Create Deal from Contacts",
    "version": "1.0.0",
    "category": "CRM",
    "summary": "Tạo CRM Deal hàng loạt từ danh sách Contact được chọn",
    "description": """
Task 9 - Tạo CRM Deal từ danh sách Contact.

Tính năng:
* Chọn nhiều Contact trên danh sách Contact (res.partner list view)
* Action "Tạo CRM Deal hàng loạt"
* Wizard nhập Deal Name, Amount, Notes, Event, Event Location
* Tự động điền Event Location từ Event đã chọn
* Kiểm tra chống trùng lặp
* Tạo Deal tương ứng cho từng Contact hợp lệ
* Sau khi tạo: chuyển đến danh sách chỉ gồm các Deal vừa tạo trong lần chạy đó
""",
    "author": "SaigonTrade",
    "depends": [
        "crm",
        "contacts",
        "event_crm",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/crm_lead_views.xml",
        "wizard/create_deal_wizard_views.xml",
    ],
    "installable": True,
    "application": False,
    "license": "LGPL-3",
}
