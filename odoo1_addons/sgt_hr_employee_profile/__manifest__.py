# -*- coding: utf-8 -*-
{
    "name": "SGT HR Employee Profile",
    "version": "19.0.1.2.0",
    "category": "Human Resources/Employees",
    "summary": "SGT employee master data, documents, personal information and HR status fields",
    "description": """
SGT HR Employee Profile
=======================
Creates the SGT custom hr.employee fields and reproduces the Work/Personal
layout used by SaigonTrade, including employee status, headcount, emergency
contacts, addresses, HR documents and portrait images.

Performance fix 19.0.1.1.0
--------------------------
Attachment-backed document fields use dedicated field subclasses which explicitly
report groupable=False and sortable=False. This prevents Odoo 19 fields_get()
from probing group-by/order support through ir.attachment access filtering when
building the Employee form metadata. Attachment security and normal upload/read
behavior are unchanged.

The installer can adopt existing manual x_ fields with the same technical
names. For many2many attachment fields it preserves existing relation data by
renaming the relation tables to the module's canonical table names before the
field definitions are loaded.
""",
    "author": "SaigonTrade",
    "license": "LGPL-3",
    "depends": ["hr"],
    "data": [
        "views/hr_employee_views.xml",
    ],
    "pre_init_hook": "pre_init_hook",
    "installable": True,
    "application": False,
    "auto_install": False,
}
