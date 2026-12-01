import logging
from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class CrmCreateDealWizard(models.TransientModel):
    _name = "crm.create.deal.wizard"
    _description = "Wizard tạo CRM Deal hàng loạt từ Contact"

    @api.model
    def _default_partner_ids(self):
        active_model = self.env.context.get("active_model")
        active_ids = self.env.context.get("active_ids")
        if active_model == "res.partner" and active_ids:
            return [(6, 0, active_ids)]
        return False

    name = fields.Char(
        string="Deal Name",
        required=True,
        help="Tên của Deal / Cơ hội sẽ được tạo",
    )

    expected_revenue = fields.Float(
        string="Amount",
        default=0.0,
        help="Doanh thu dự kiến của Deal",
    )

    description = fields.Html(
        string="Notes",
        help="Ghi chú chi tiết cho Deal",
    )

    event_id = fields.Many2one(
        "event.event",
        string="Event",
        help="Sự kiện liên kết với Deal (nếu có)",
    )

    event_location = fields.Char(
        string="Event Location",
        help="Địa điểm tổ chức sự kiện",
    )

    partner_ids = fields.Many2many(
        "res.partner",
        string="Contacts",
        default=_default_partner_ids,
        help="Danh sách Contact được chọn để tạo Deal",
    )

    @api.onchange("event_id")
    def _onchange_event_id(self):
        """Tự động điền địa điểm sự kiện từ thông tin của event.event."""
        if self.event_id:
            location_parts = []
            if self.event_id.address_inline:
                location_parts.append(self.event_id.address_inline)
            elif self.event_id.address_id:
                addr = self.event_id.address_id
                part = addr.contact_address_inline or addr.name
                if part:
                    location_parts.append(part)
            
            if location_parts:
                self.event_location = ", ".join(location_parts)

    def action_create_deals(self):
        """
        Xử lý tạo Deal hàng loạt cho các Contact được chọn.
        Kiểm tra duplicate:
        - Có Event: partner_id + event_id
        - Không có Event: partner_id + event_id=False + name
        """
        self.ensure_one()

        if not self.partner_ids:
            raise UserError(_("Vui lòng chọn ít nhất một Contact để tạo CRM Deal."))

        Lead = self.env["crm.lead"]
        created_lead_ids = []
        duplicate_partners = self.env["res.partner"]

        for partner in self.partner_ids:
            # 1. Xây dựng domain kiểm tra duplicate
            if self.event_id:
                domain = [
                    ("partner_id", "=", partner.id),
                    ("event_id", "=", self.event_id.id),
                ]
            else:
                domain = [
                    ("partner_id", "=", partner.id),
                    ("event_id", "=", False),
                    ("name", "=", self.name),
                ]

            existing_lead = Lead.search(domain, limit=1)
            if existing_lead:
                _logger.info(
                    "[TASK 9] Duplicate found for Contact '%s' (ID %s), Lead ID: %s",
                    partner.name,
                    partner.id,
                    existing_lead.id,
                )
                duplicate_partners |= partner
                continue

            # 2. Chuẩn bị dữ liệu Deal mới
            lead_vals = {
                "name": self.name,
                "partner_id": partner.id,
                "expected_revenue": self.expected_revenue or 0.0,
                "description": str(self.description) if self.description else False,
                "event_id": self.event_id.id if self.event_id else False,
                "event_location": self.event_location or False,
                "type": "opportunity",
            }

            lead = Lead.create(lead_vals)
            created_lead_ids.append(lead.id)
            _logger.info(
                "[TASK 9] Created Deal '%s' (ID %s) for Contact '%s' (ID %s)",
                lead.name,
                lead.id,
                partner.name,
                partner.id,
            )

        total_selected = len(self.partner_ids)
        total_created = len(created_lead_ids)
        total_duplicates = len(duplicate_partners)

        # 3. Xử lý phản hồi theo kết quả
        if total_created == 0:
            dup_names = ", ".join(duplicate_partners.mapped("name"))
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Không tạo Deal mới (Trùng lặp)"),
                    "message": _(
                        "Tất cả %s Contact được chọn đều đã có Deal tương ứng: %s."
                    ) % (total_selected, dup_names),
                    "type": "warning",
                    "sticky": True,
                },
            }

        # Action mở danh sách chỉ chứa các Deal vừa tạo
        action = {
            "name": _("CRM Deals vừa tạo"),
            "type": "ir.actions.act_window",
            "res_model": "crm.lead",
            "view_mode": "list,form",
            "domain": [("id", "in", created_lead_ids)],
            "context": {"default_type": "opportunity"},
            "target": "current",
        }

        if total_duplicates > 0:
            dup_names = ", ".join(duplicate_partners.mapped("name"))
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Tạo CRM Deal hoàn tất"),
                    "message": _(
                        "Đã chọn: %s Contact | Tạo mới: %s Deal | Bỏ qua: %s Contact bị trùng (%s)."
                    ) % (total_selected, total_created, total_duplicates, dup_names),
                    "type": "warning",
                    "sticky": False,
                    "next": action,
                },
            }

        return action
