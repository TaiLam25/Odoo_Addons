{
    "name": "SGT Odoo HubSpot Contact Sync",
    "version": "1.1",
    "category": "Sales/CRM",
    "summary": "Đồng bộ Contact hai chiều giữa Odoo 19 và HubSpot CRM API (Task 18)",
    "author": "SGT",
    "depends": ["base", "contacts", "mail"],
    "data": [
        "views/res_partner_views.xml",
        "data/ir_cron.xml",
    ],
    "installable": True,
    "application": False,
    "license": "LGPL-3",
}
