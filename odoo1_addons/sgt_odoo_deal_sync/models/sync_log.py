from odoo import fields, models


class SgtOdooDealSyncLog(models.Model):
    _name = "sgt.odoo.deal.sync.log"
    _description = "Odoo Deal Synchronization Log"
    _order = "create_date desc"

    lead_id = fields.Many2one(
        "crm.lead",
        string="CRM Deal",
        ondelete="cascade",
    )

    lead_name = fields.Char(
        string="Deal Name",
    )

    operation = fields.Selection(
        [
            ("create", "Create"),
            ("update", "Update"),
            ("retry", "Retry"),
            ("batch", "Batch"),
            ("test", "Connection Test"),
        ],
        string="Operation",
        required=True,
    )

    status = fields.Selection(
        [
            ("success", "Success"),
            ("error", "Error"),
        ],
        string="Status",
        required=True,
    )

    remote_id = fields.Integer(
        string="Odoo2 Deal ID",
    )

    message = fields.Text(
        string="Message",
    )

    create_date = fields.Datetime(
        string="Date",
        readonly=True,
    )

    def action_retry_sync(self):
        """Kích hoạt đồng bộ lại Deal tương ứng từ dòng Log."""
        res = True
        for log in self:
            if log.lead_id:
                res = log.lead_id.action_sync_to_odoo2()
        return res