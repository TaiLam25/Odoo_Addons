from odoo import fields, models


class SGTRemoteOdoo(models.Model):
    _name = "sgt.remote.odoo"
    _description = "Remote Odoo Configuration"

    name = fields.Char(
        string="Tên cấu hình",
        required=True
    )

    url = fields.Char(
        string="Odoo URL",
        required=True
    )

    database = fields.Char(
        string="Database",
        required=True
    )

    username = fields.Char(
        string="Username",
        required=True
    )

    password = fields.Char(
        string="Password",
        required=True
    )

    active = fields.Boolean(
        string="Active",
        default=True
    )

    timeout = fields.Integer(
        string="Timeout",
        default=15
    )