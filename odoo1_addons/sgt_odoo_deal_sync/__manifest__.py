{
    "name": "SGT Odoo Deal Sync",
    "version": "19.0.1.0.0",
    "category": "CRM",
    "summary": "Synchronize CRM Deals from Odoo1 to Odoo2",
    "description": """
SGT Odoo Deal Sync
==================

Đồng bộ CRM Deals / Opportunities từ Odoo 1 sang Odoo 2 qua XML-RPC.
    """,
    "author": "SaigonTrade",
    "license": "LGPL-3",
    "depends": [
        "crm",
        "base_setup",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/ir_cron.xml",
        "views/crm_lead_views.xml",
        "views/sync_log_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
}