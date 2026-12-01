{
    "name": "SGT Odoo HubSpot Deal Sync",
    "version": "19.0.1.0.0",
    "category": "CRM",
    "summary": "Sync Odoo CRM Deals to HubSpot",
    "description": """
SGT Task 17: Odoo CRM Deal -> HubSpot Deal Sync

Features:
- Sync Odoo CRM Deal to HubSpot
- Store HubSpot Deal ID
- Prevent duplicate deals via odoo_deal_id
- Sync status, date, and error tracking
- Retry HubSpot Sync
- Dynamic Deal-Contact association via HubSpot v4 Associations API
- Automatic background synchronization via Cron
    """,
    "author": "SGT",
    "license": "LGPL-3",
    "depends": [
        "crm",
        "mail",
    ],
    "external_dependencies": {
        "python": ["requests"],
    },
    "data": [
        "security/ir.model.access.csv",
        "views/crm_lead_views.xml",
        "data/ir_cron.xml",
    ],
    "installable": True,
    "application": False,
}