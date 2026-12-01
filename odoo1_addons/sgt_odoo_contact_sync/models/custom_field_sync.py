import re
import logging
from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class SGTSyncCustomField(models.Model):
    _name = "sgt.sync.custom.field"
    _description = "Dynamic Custom Field Mapping for Contact Sync"
    _order = "sequence, id"

    sequence = fields.Integer(string="Sequence", default=10)
    field_description = fields.Char(string="Tên hiển thị (Label)", required=True)
    name = fields.Char(string="Tên trường Odoo 1 (crm.lead)", required=True)
    remote_field_name = fields.Char(string="Tên trường Odoo 2 (res.partner)", required=True)
    ttype = fields.Selection(
        [
            ("char", "Văn bản ngắn (Char)"),
            ("text", "Văn bản dài (Text)"),
            ("integer", "Số nguyên (Integer)"),
            ("float", "Số thực (Float)"),
            ("boolean", "Đúng/Sai (Boolean)"),
            ("date", "Ngày (Date)"),
            ("datetime", "Ngày giờ (Datetime)"),
        ],
        string="Kiểu dữ liệu",
        default="char",
        required=True,
    )
    required = fields.Boolean(string="Bắt buộc", default=False)
    active = fields.Boolean(string="Đang hoạt động", default=True)
    state = fields.Selection(
        [
            ("draft", "Chưa tạo"),
            ("ready", "Sẵn sàng đồng bộ"),
            ("error", "Lỗi"),
        ],
        string="Trạng thái",
        default="ready",
    )
    status_message = fields.Char(string="Ghi chú trạng thái")


    @api.model
    def normalize_field_name(self, raw_name, prefix="x_"):
        """Clean and normalize a field technical name."""
        if not raw_name:
            return ""
        name = raw_name.strip().lower()
        name = re.sub(r"[^a-z0-9_]", "_", name)
        name = re.sub(r"_+", "_", name)
        if not name.startswith(prefix):
            name = prefix + name
        return name

    def action_provision_remote(self):
        """Provision this field on remote Odoo 2 via XML-RPC if missing."""
        self.ensure_one()
        lead_env = self.env["crm.lead"]
        config = lead_env._get_remote_config()
        client = lead_env._get_odoo2_client(config)
        client.authenticate()

        created_id = client.ensure_remote_custom_field(
            field_name=self.remote_field_name,
            field_type=self.ttype,
            field_label=self.field_description,
            model="res.partner",
        )
        if created_id:
            self.write({
                "state": "ready",
                "status_message": f"Đã tự động tạo trên Odoo 2 (ID: {created_id})",
            })
        else:
            self.write({
                "state": "ready",
                "status_message": "Trường đã tồn tại sẵn trên Odoo 2",
            })
        return True
