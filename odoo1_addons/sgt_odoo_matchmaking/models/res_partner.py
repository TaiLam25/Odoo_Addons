from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    matchmaking_count = fields.Integer(
        string="Số hồ sơ Match Making",
        compute="_compute_matchmaking_count",
        compute_sudo=True,
        help="Tổng số hồ sơ Match Making mà đối tác này tham gia (ở vị trí Bên A hoặc Bên B).",
    )

    def _compute_matchmaking_count(self):
        """Tính số lượng hồ sơ Match Making liên quan đến đối tác hiện tại."""
        for partner in self:
            partner.matchmaking_count = self.env["mm.lead"].search_count(
                [
                    "|",
                    ("partner_id", "=", partner.id),
                    ("partner_id_2", "=", partner.id),
                ]
            )

    def action_view_matchmaking(self):
        """Mở danh sách các hồ sơ Match Making liên quan đến đối tác này."""
        self.ensure_one()
        return {
            "name": f"Match Making - {self.name}",
            "type": "ir.actions.act_window",
            "res_model": "mm.lead",
            "view_mode": "kanban,list,form",
            "domain": [
                "|",
                ("partner_id", "=", self.id),
                ("partner_id_2", "=", self.id),
            ],
            "context": {
                "default_partner_id": self.id,
            },
        }
