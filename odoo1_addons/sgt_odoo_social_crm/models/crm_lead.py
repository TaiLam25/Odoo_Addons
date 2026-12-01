from odoo import api, fields, models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    x_social_platform = fields.Selection(
        [
            ("facebook", "Facebook"),
            ("tiktok", "TikTok"),
        ],
        string="Social Platform",
        index=True,
    )

    x_social_profile_name = fields.Char(
        string="Social Profile Name",
    )

    x_social_profile_url = fields.Char(
        string="Social Profile URL",
    )

    x_social_post_url = fields.Char(
        string="Social Post URL",
    )

    x_social_page_url = fields.Char(
        string="Social Page URL",
    )

    x_social_post_text = fields.Text(
        string="Social Post Text",
    )

    x_social_external_id = fields.Char(
        string="Social External ID",
        index=True,
    )

    x_social_api_created = fields.Boolean(
        string="Created From Social API",
        default=False,
    )

    x_social_last_sync = fields.Datetime(
        string="Last Social Sync",
    )

    x_social_log_ids = fields.One2many(
        "sgt.social.log",
        "lead_id",
        string="Social Logs",
    )

    x_social_log_count = fields.Integer(
        string="Social Interactions",
        compute="_compute_social_log_count",
    )

    @api.depends("x_social_log_ids")
    def _compute_social_log_count(self):
        for lead in self:
            lead.x_social_log_count = len(lead.x_social_log_ids)

    def action_open_social_profile(self):
        self.ensure_one()

        if not self.x_social_profile_url:
            return False

        return {
            "type": "ir.actions.act_url",
            "url": self.x_social_profile_url,
            "target": "new",
        }

    def action_open_social_post(self):
        self.ensure_one()

        if not self.x_social_post_url:
            return False

        return {
            "type": "ir.actions.act_url",
            "url": self.x_social_post_url,
            "target": "new",
        }

    def action_view_social_logs(self):
        self.ensure_one()

        return {
            "type": "ir.actions.act_window",
            "name": "Social Interactions",
            "type": "ir.actions.act_window",
            "res_model": "sgt.social.log",
            "view_mode": "list,form",
            "domain": [
                ("lead_id", "=", self.id),
            ],
            "context": {
                "default_lead_id": self.id,
                "default_social_channel_id": (
                    self._get_social_channel().id
                    if self._get_social_channel()
                    else False
                ),
            },
        }

    def _get_social_channel(self):
        self.ensure_one()

        if not self.x_social_platform:
            return self.env["sgt.social.channel"]

        return self.env["sgt.social.channel"].search(
            [
                (
                    "code",
                    "=",
                    self.x_social_platform.upper(),
                )
            ],
            limit=1,
        )