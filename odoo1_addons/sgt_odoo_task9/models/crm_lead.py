from odoo import fields, models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    event_location = fields.Char(
        string="Event Location",
        help="Địa điểm tổ chức sự kiện liên kết với Deal/Opportunity",
    )
