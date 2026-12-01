{
    "name": "SGT Social CRM Deal",
    "version": "19.0.1.0.0",
    "summary": "Create CRM Deals from Facebook and TikTok",
    "description": """
SGT Social CRM Deal
===================

REST API for creating CRM Deals from Facebook/TikTok.

Features:
- Facebook/TikTok Social Platform
- Social profile information
- Social post information
- REST API
- API Key authentication
- CORS configuration
- Social interaction logs
- Automatic CRM Lead/Deal creation
    """,
    "category": "CRM",
    "author": "SaigonTrade",
    "license": "LGPL-3",
    "depends": [
        "crm",
        "contacts",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/social_channel_views.xml",
        "views/social_log_views.xml",
        "views/crm_lead_views.xml",
    ],
    "installable": True,
    "application": True,
}