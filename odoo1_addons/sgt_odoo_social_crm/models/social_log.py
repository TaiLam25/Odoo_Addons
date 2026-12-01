from odoo import fields, models


class SGTSocialLog(models.Model):
    _name = "sgt.social.log"
    _description = "Social Interaction Log"
    _order = "create_date desc"

    lead_id = fields.Many2one(
        "crm.lead",
        string="CRM Deal",
        required=True,
        ondelete="cascade",
    )

    social_channel_id = fields.Many2one(
        "sgt.social.channel",
        string="Social Channel",
    )

    action = fields.Selection(
        [
            ("create", "Create Deal"),
            ("message", "Message"),
            ("followup", "Follow-up"),
            ("update", "Update"),
            ("api", "API"),
        ],
        string="Action",
        required=True,
        default="create",
    )

    message = fields.Text(
        string="Message",
    )

    result = fields.Text(
        string="Result",
    )

    user_id = fields.Many2one(
        "res.users",
        string="User",
        default=lambda self: self.env.user,
    )

    create_date = fields.Datetime(
        string="Datetime",
        readonly=True,
    )