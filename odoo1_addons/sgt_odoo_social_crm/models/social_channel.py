from odoo import fields, models


class SGTSocialChannel(models.Model):
    _name = "sgt.social.channel"
    _description = "Social Channel"
    _order = "name"

    name = fields.Char(
        string="Channel Name",
        required=True,
    )

    code = fields.Char(
        string="Code",
        required=True,
    )

    active = fields.Boolean(
        string="Active",
        default=True,
    )

    description = fields.Text(
        string="Description",
    )

    color = fields.Integer(
        string="Color",
        default=0,
    )

    _code_unique = models.Constraint(
        "UNIQUE(code)",
        "Social channel code must be unique.",
    )