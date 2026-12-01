import re
import logging
from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class SGTCreateCustomFieldWizard(models.TransientModel):
    _name = "sgt.create.custom.field.wizard"
    _description = "Wizard tự tạo Custom Field đồng bộ Odoo 1 & Odoo 2"

    field_description = fields.Char(
        string="Tên hiển thị trường (Label)",
        required=True,
    )

    field_name = fields.Char(
        string="Tên kỹ thuật trên Odoo 1 (crm.lead)",
        required=True,
        help="Phải bắt đầu bằng 'x_'. Hệ thống sẽ tự động thêm 'x_' nếu bạn chưa điền.",
    )

    remote_field_name = fields.Char(
        string="Tên kỹ thuật trên Odoo 2 (res.partner)",
        help="Để trống để hệ thống tự động sinh theo mẫu: x_custome_fields_<tên>",
    )

    ttype = fields.Selection(
        [
            ("char", "Văn bản ngắn (Char)"),
            ("text", "Văn bản nhiều dòng (Text)"),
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

    required = fields.Boolean(
        string="Trường bắt buộc khi đồng bộ",
        default=False,
    )

    add_to_views = fields.Boolean(
        string="Tự động thêm vào Form View cả Odoo 1 và Odoo 2",
        default=True,
        help="Nếu chọn, trường này sẽ tự động xuất hiện trên tab Custom Fields của cả 2 hệ thống.",
    )

    @api.onchange("field_description")
    def _onchange_field_description(self):
        """Auto suggest technical names based on field label."""
        if self.field_description and not self.field_name:
            # Slugify label to ascii
            cleaned = self.field_description.strip().lower()
            cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", cleaned)
            cleaned = re.sub(r"_+", "_", cleaned).strip("_")
            if cleaned:
                self.field_name = f"x_{cleaned}"
                self.remote_field_name = f"x_custome_fields_{cleaned}"

    @api.onchange("field_name")
    def _onchange_field_name(self):
        """Ensure field_name has prefix x_ and suggest remote name."""
        if self.field_name:
            normalized = self.field_name.strip().lower()
            normalized = re.sub(r"[^a-z0-9_]", "_", normalized)
            normalized = re.sub(r"_+", "_", normalized)
            if not normalized.startswith("x_"):
                normalized = f"x_{normalized}"
            self.field_name = normalized
            if not self.remote_field_name:
                suffix = normalized[2:] if normalized.startswith("x_") else normalized
                self.remote_field_name = f"x_custome_fields_{suffix}"

    def action_create_custom_field(self):
        """
        Main execution action:
        1. Create manual field in Odoo 1 (crm.lead)
        2. Create manual field in Odoo 2 (res.partner) via XML-RPC
        3. Save mapping in sgt.sync.custom.field
        4. Add to Odoo 1 form view & Odoo 2 form view
        """
        self.ensure_one()

        # 1. Clean names
        f_name = (self.field_name or "").strip().lower()
        if not f_name.startswith("x_"):
            f_name = f"x_{f_name}"
        f_name = re.sub(r"[^a-z0-9_]", "_", f_name)

        r_name = (self.remote_field_name or "").strip().lower()
        if not r_name:
            suffix = f_name[2:] if f_name.startswith("x_") else f_name
            r_name = f"x_custome_fields_{suffix}"
        if not r_name.startswith("x_"):
            r_name = f"x_{r_name}"
        r_name = re.sub(r"[^a-z0-9_]", "_", r_name)

        # 2. Check if already exists in mapping table
        SyncFieldModel = self.env["sgt.sync.custom.field"]
        existing = SyncFieldModel.search([
            "|",
            ("name", "=", f_name),
            ("remote_field_name", "=", r_name),
        ], limit=1)
        if existing:
            raise UserError(
                _("Trường kỹ thuật '%s' hoặc remote '%s' đã được cấu hình trước đó!")
                % (f_name, r_name)
            )

        # 3. Create on Odoo 1 (crm.lead) via ir.model.fields
        lead_model = self.env["ir.model"].search([("model", "=", "crm.lead")], limit=1)
        if not lead_model:
            raise UserError(_("Không tìm thấy model 'crm.lead' trong hệ thống."))

        field_local = self.env["ir.model.fields"].search([
            ("model_id", "=", lead_model.id),
            ("name", "=", f_name),
        ], limit=1)

        if not field_local:
            try:
                field_local = self.env["ir.model.fields"].create({
                    "name": f_name,
                    "model_id": lead_model.id,
                    "field_description": self.field_description,
                    "ttype": self.ttype,
                    "state": "manual",
                })
                _logger.info("[CUSTOM-FIELD] Created field '%s' on Odoo 1 crm.lead (ID: %s)", f_name, field_local.id)
            except Exception as e:
                _logger.exception("Error creating local field %s: %s", f_name, e)
                raise UserError(_("Lỗi tạo trường trên Odoo 1: %s") % str(e))

        # 4. Create on Odoo 2 (res.partner) via XML-RPC
        lead_obj = self.env["crm.lead"]
        config = lead_obj._get_remote_config()
        client = lead_obj._get_odoo2_client(config)
        client.authenticate()

        try:
            remote_id = client.ensure_remote_custom_field(
                field_name=r_name,
                field_type=self.ttype,
                field_label=self.field_description,
                model="res.partner",
            )
            _logger.info("[CUSTOM-FIELD] Created field '%s' on Odoo 2 res.partner (ID: %s)", r_name, remote_id)
        except Exception as e:
            _logger.exception("Error creating remote field %s: %s", r_name, e)
            raise UserError(_("Lỗi tạo trường từ xa trên Odoo 2 qua XML-RPC:\n%s") % str(e))

        # 5. Save in sgt.sync.custom.field
        sync_field_rec = SyncFieldModel.create({
            "name": f_name,
            "field_description": self.field_description,
            "remote_field_name": r_name,
            "ttype": self.ttype,
            "required": self.required,
            "active": True,
            "state": "ready",
            "status_message": f"Sẵn sàng đồng bộ. Local ID: {field_local.id}, Remote: {r_name}",
        })

        # 6. Add field to Form Views if requested
        if self.add_to_views:
            # A. Local Odoo 1 Form View
            self._add_field_to_local_view(f_name)
            # B. Remote Odoo 2 Form View
            self._add_field_to_remote_view(client, r_name)

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Tạo Custom Field Thành Công!"),
                "message": _(
                    "Đã tự động tạo trường '%s' (%s) trên Odoo 1 và trường '%s' trên Odoo 2.\n"
                    "Trường đã sẵn sàng để nhập liệu và đồng bộ tự động."
                ) % (self.field_description, f_name, r_name),
                "type": "success",
                "sticky": False,
                "next": {
                    "type": "ir.actions.act_window",
                    "res_model": "sgt.sync.custom.field",
                    "res_id": sync_field_rec.id,
                    "views": [[False, "form"]],
                    "target": "current",
                },
            },
        }

    def _add_field_to_local_view(self, f_name):
        """Append field tag to view_crm_lead_form_contact_sync in Odoo 1."""
        try:
            view = self.env.ref("sgt_odoo_contact_sync.view_crm_lead_form_contact_sync", raise_if_not_found=False)
            if view and f_name not in (view.arch_db or ""):
                # Insert inside notebook dynamic custom fields group
                target_tag = '</group>\n                    </group>\n                </page>'
                field_tag = f'                        <field name="{f_name}"/>\n'
                new_insertion = f'                    <group string="Dynamic Custom Fields (Người dùng tạo thêm)">\n{field_tag}                    </group>\n'
                
                arch = view.arch_db
                if 'string="Dynamic Custom Fields (Người dùng tạo thêm)"' in arch:
                    # Append inside existing group
                    marker = 'string="Dynamic Custom Fields (Người dùng tạo thêm)">'
                    new_arch = arch.replace(marker, f'{marker}\n{field_tag}')
                else:
                    new_arch = arch.replace(target_tag, f'{new_insertion}                </page>')
                
                view.write({"arch_db": new_arch})
                _logger.info("[VIEW-UPDATE] Added field '%s' to Odoo 1 form view", f_name)
        except Exception as e:
            _logger.warning("Could not automatically update Odoo 1 form view for %s: %s", f_name, e)

    def _add_field_to_remote_view(self, client, r_name):
        """Append field tag to res.partner.form.custom.sync.odoo1 in Odoo 2."""
        try:
            existing = client.search("ir.ui.view", [["name", "=", "res.partner.form.custom.sync.odoo1"]])
            if existing:
                view_data = client.read("ir.ui.view", existing, ["arch"])[0]
                arch = view_data.get("arch", "")
                if r_name not in arch:
                    marker = '<group string="Event and Details">'
                    insertion = f'<field name="{r_name}"/>\n'
                    new_arch = arch.replace(marker, f'{marker}\n{insertion}')
                    client.write("ir.ui.view", existing, {"arch": new_arch})
                    _logger.info("[VIEW-UPDATE] Added field '%s' to Odoo 2 form view", r_name)
        except Exception as e:
            _logger.warning("Could not automatically update Odoo 2 form view for %s: %s", r_name, e)
