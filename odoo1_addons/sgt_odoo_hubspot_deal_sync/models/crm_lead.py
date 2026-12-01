import json
import logging
import requests

from odoo import api, fields, models
from markupsafe import Markup


_logger = logging.getLogger(__name__)


class CrmLead(models.Model):
    _inherit = "crm.lead"

    # ============================================================
    # HUBSPOT SYNC FIELDS
    # ============================================================

    x_hubspot_deal_id = fields.Char(
        string="HubSpot Deal ID",
        copy=False,
        readonly=True,
        index=True,
    )

    x_hubspot_sync_status = fields.Selection(
        selection=[
            ("pending", "Pending"),
            ("success", "Success"),
            ("failed", "Failed"),
        ],
        string="HubSpot Sync Status",
        copy=False,
        index=True,
    )

    x_hubspot_sync_date = fields.Datetime(
        string="HubSpot Sync Date",
        copy=False,
        readonly=True,
    )

    x_hubspot_sync_error = fields.Text(
        string="HubSpot Sync Error",
        copy=False,
        readonly=True,
    )

    x_hubspot_sync_log = fields.Text(
        string="HubSpot Sync Log",
        copy=False,
        readonly=True,
    )

    # ============================================================
    # HUBSPOT CONFIG
    # ============================================================

    def _get_hubspot_token(self):
        """
        Lấy HubSpot Private App Token từ Odoo System Parameters.

        Key:
            sgt_hubspot.api_token
        """
        token = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("sgt_hubspot.api_token")
        )

        if not token or not token.strip():
            raise ValueError(
                "Chưa cấu hình HubSpot API Token.\n\n"
                "Vào:\n"
                "Settings → Technical → Parameters → System Parameters\n\n"
                "Tạo parameter:\n"
                "sgt_hubspot.api_token\n\n"
                "Value:\n"
                "HubSpot Private App Token"
            )

        token = token.strip()
        if token.lower().startswith("bearer "):
            token = token[7:].strip()

        if not token:
            raise ValueError(
                "Chưa cấu hình HubSpot API Token hợp lệ trong System Parameters (sgt_hubspot.api_token)."
            )

        return token

    def _get_hubspot_headers(self):
        return {
            "Authorization": f"Bearer {self._get_hubspot_token()}",
            "Content-Type": "application/json",
        }

    def _get_hubspot_base_url(self):
        return "https://api.hubapi.com"

    # ============================================================
    # HUBSPOT HTTP REQUEST
    # ============================================================

    def _hubspot_request(
        self,
        method,
        endpoint,
        payload=None,
        params=None,
    ):
        """
        Gửi request tới HubSpot API với timeout 30 giây.
        """
        url = f"{self._get_hubspot_base_url()}{endpoint}"
        headers = self._get_hubspot_headers()

        try:
            response = requests.request(
                method=method,
                url=url,
                headers=headers,
                json=payload,
                params=params,
                timeout=30,
            )
        except requests.exceptions.Timeout:
            _logger.error("HubSpot API timeout sau 30 giây: %s %s", method, url)
            raise ValueError("HubSpot API timeout sau 30 giây.")
        except requests.exceptions.ConnectionError:
            _logger.error("Không thể kết nối tới HubSpot API: %s %s", method, url)
            raise ValueError("Không thể kết nối tới HubSpot API.")
        except requests.exceptions.RequestException as error:
            _logger.error("HubSpot request error (%s %s): %s", method, url, error)
            raise ValueError(f"HubSpot request error: {error}")

        return response

    # ============================================================
    # STAGE MAPPING
    # ============================================================

    def _get_hubspot_stage(self):
        """
        Map stage Odoo -> internal stage HubSpot.
        """
        self.ensure_one()

        if not self.stage_id:
            return False

        stage_name = (self.stage_id.name or "").strip().lower()

        # Dictionary mặc định theo yêu cầu
        mapping = {
            "new": "appointmentscheduled",
            "qualified": "qualifiedtobuy",
            "proposition": "presentationscheduled",
            "won": "closedwon",
            "lost": "closedlost",
        }

        # Cho phép bổ sung tùy biến qua System Parameter nếu có
        custom_param = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("sgt_hubspot.stage_mapping")
        )
        if custom_param:
            try:
                custom_dict = json.loads(custom_param)
                if isinstance(custom_dict, dict):
                    for k, v in custom_dict.items():
                        mapping[k.strip().lower()] = str(v).strip()
            except Exception:
                _logger.warning("Cấu hình sgt_hubspot.stage_mapping không hợp lệ.")

        return mapping.get(stage_name, False)

    # ============================================================
    # OWNER MAPPING
    # ============================================================

    def _get_hubspot_owner_id(self):
        """
        Map Odoo user_id -> HubSpot owner ID.

        System Parameter:
            sgt_hubspot.owner_mapping

        Format JSON ví dụ:
            {"2": "123456789", "5": "987654321"}
        """
        self.ensure_one()

        if not self.user_id:
            return False

        mapping_json = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("sgt_hubspot.owner_mapping")
        )

        if not mapping_json:
            return False

        try:
            mapping = json.loads(mapping_json)
            if isinstance(mapping, dict):
                return mapping.get(str(self.user_id.id), False)
        except Exception:
            _logger.exception("HubSpot owner mapping không hợp lệ.")
            return False

        return False

    # ============================================================
    # EVENT FIELDS HELPERS
    # ============================================================

    def _get_event_name(self):
        """
        Lấy Event từ field tùy chỉnh nếu tồn tại.
        """
        self.ensure_one()

        for field_name in ("x_event", "event"):
            if field_name in self._fields:
                value = getattr(self, field_name, False)
                if value:
                    if hasattr(value, "display_name") and value.display_name:
                        return str(value.display_name)
                    return str(value)

        return ""

    def _get_event_location(self):
        """
        Lấy Event Location từ field tùy chỉnh nếu tồn tại.
        """
        self.ensure_one()

        for field_name in ("x_event_location", "event_location"):
            if field_name in self._fields:
                value = getattr(self, field_name, False)
                if value:
                    if hasattr(value, "display_name") and value.display_name:
                        return str(value.display_name)
                    return str(value)

        return ""

    # ============================================================
    # CONTACT DETAILS HELPERS
    # ============================================================

    def _get_contact_email(self):
        """
        Lấy email từ Lead trước, fallback sang Contact partner_id.
        """
        self.ensure_one()

        if self.email_from:
            return self.email_from.strip()

        if self.partner_id and self.partner_id.email:
            return self.partner_id.email.strip()

        return False

    def _get_contact_phone(self):
        """
        Lấy phone/mobile từ Lead trước, fallback sang Contact partner_id.
        """
        self.ensure_one()

        if self.phone:
            return self.phone.strip()

        if hasattr(self, "mobile") and self.mobile:
            return self.mobile.strip()

        if self.partner_id and self.partner_id.phone:
            return self.partner_id.phone.strip()

        if self.partner_id and hasattr(self.partner_id, "mobile") and self.partner_id.mobile:
            return self.partner_id.mobile.strip()

        return ""

    # ============================================================
    # BUILD HUBSPOT DEAL PROPERTIES
    # ============================================================

    def _build_hubspot_properties(self):
        """
        Chuyển dữ liệu Odoo CRM Lead thành HubSpot Deal properties.
        """
        self.ensure_one()

        properties = {}

        # 1. Deal name
        properties["dealname"] = self.name or ""

        # 2. Amount
        properties["amount"] = str(self.expected_revenue or 0)

        # 3. Odoo Deal ID (Khóa chính chống duplicate)
        properties["odoo_deal_id"] = str(self.id)

        # 4. Phone
        phone = self._get_contact_phone()
        if phone:
            properties["odoo_phone"] = phone

        # 5. Email
        email = self._get_contact_email()
        if email:
            properties["odoo_email"] = email

        # 6. Salesperson
        if self.user_id:
            properties["odoo_salesperson"] = self.user_id.name

        # 7. Odoo Stage
        if self.stage_id:
            properties["odoo_stage"] = self.stage_id.name

        # 8. HubSpot Stage
        hubspot_stage = self._get_hubspot_stage()
        if hubspot_stage:
            properties["dealstage"] = hubspot_stage

        # 9. HubSpot Owner ID
        hubspot_owner_id = self._get_hubspot_owner_id()
        if hubspot_owner_id:
            properties["hubspot_owner_id"] = str(hubspot_owner_id)

        # 10. Event
        event_name = self._get_event_name()
        if event_name:
            properties["odoo_event"] = event_name

        # 11. Event Location
        event_location = self._get_event_location()
        if event_location:
            properties["odoo_event_location"] = event_location

        return properties

    # ============================================================
    # FIND HUBSPOT DEAL BY ODOO ID
    # ============================================================

    def _find_hubspot_deal_by_odoo_id(self):
        """
        Tìm Deal trên HubSpot bằng odoo_deal_id.
        Đây là bước quan trọng để tránh tạo duplicate Deal.
        """
        self.ensure_one()

        payload = {
            "filterGroups": [
                {
                    "filters": [
                        {
                            "propertyName": "odoo_deal_id",
                            "operator": "EQ",
                            "value": str(self.id),
                        }
                    ]
                }
            ],
            "properties": [
                "dealname",
                "amount",
                "dealstage",
                "hubspot_owner_id",
                "odoo_deal_id",
            ],
            "limit": 1,
        }

        response = self._hubspot_request(
            "POST",
            "/crm/v3/objects/deals/search",
            payload=payload,
        )

        if not response.ok:
            _logger.error(
                "HubSpot Search Deal Error %s: %s",
                response.status_code,
                response.text,
            )
            raise ValueError(
                f"HubSpot Search Deal Error {response.status_code}: {response.text}"
            )

        data = response.json()
        results = data.get("results", [])

        if not results:
            return False

        return results[0]

    # ============================================================
    # CREATE HUBSPOT DEAL
    # ============================================================

    def _create_hubspot_deal(self, properties):
        """
        Tạo Deal mới trên HubSpot.
        """
        payload = {
            "properties": properties,
        }

        response = self._hubspot_request(
            "POST",
            "/crm/v3/objects/deals",
            payload=payload,
        )

        if not response.ok:
            _logger.error(
                "HubSpot Create Deal Error %s: %s",
                response.status_code,
                response.text,
            )
            raise ValueError(
                f"HubSpot Create Deal Error {response.status_code}: {response.text}"
            )

        return response.json()

    # ============================================================
    # UPDATE HUBSPOT DEAL
    # ============================================================

    def _update_hubspot_deal(self, hubspot_deal_id, properties):
        """
        Cập nhật Deal đã tồn tại trên HubSpot.
        """
        payload = {
            "properties": properties,
        }

        response = self._hubspot_request(
            "PATCH",
            f"/crm/v3/objects/deals/{hubspot_deal_id}",
            payload=payload,
        )

        if not response.ok:
            _logger.error(
                "HubSpot Update Deal Error %s: %s",
                response.status_code,
                response.text,
            )
            raise ValueError(
                f"HubSpot Update Deal Error {response.status_code}: {response.text}"
            )

        return response.json()

    # ============================================================
    # FIND HUBSPOT CONTACT BY EMAIL
    # ============================================================

    def _find_hubspot_contact_by_email(self, email):
        """
        Tìm Contact trên HubSpot bằng email.
        """
        if not email:
            return False

        payload = {
            "filterGroups": [
                {
                    "filters": [
                        {
                            "propertyName": "email",
                            "operator": "EQ",
                            "value": email,
                        }
                    ]
                }
            ],
            "properties": [
                "email",
                "firstname",
                "lastname",
            ],
            "limit": 1,
        }

        response = self._hubspot_request(
            "POST",
            "/crm/v3/objects/contacts/search",
            payload=payload,
        )

        if not response.ok:
            _logger.warning(
                "HubSpot Contact Search Error %s: %s",
                response.status_code,
                response.text,
            )
            return False

        data = response.json()
        results = data.get("results", [])

        if not results:
            return False

        return results[0]

    # ============================================================
    # GET DEAL -> CONTACT ASSOCIATION TYPE DYNAMICALLY
    # ============================================================

    def _get_deal_contact_association_type(self):
        """
        Lấy association category và type ID động từ HubSpot API.
        Không hard-code giá trị cố định.
        """
        response = self._hubspot_request(
            "GET",
            "/crm/v4/associations/deals/contacts/labels",
        )

        if not response.ok:
            _logger.warning(
                "Không lấy được Deal-Contact association labels (%s): %s",
                response.status_code,
                response.text,
            )
            return "HUBSPOT_DEFINED", 3

        data = response.json()
        results = data.get("results", [])

        if not results:
            return "HUBSPOT_DEFINED", 3

        # Ưu tiên association mặc định của HubSpot (HUBSPOT_DEFINED)
        for item in results:
            if item.get("category") == "HUBSPOT_DEFINED" and item.get("typeId"):
                return "HUBSPOT_DEFINED", item.get("typeId")

        # Fallback vào kết quả đầu tiên nếu có
        if results[0].get("typeId"):
            return results[0].get("category", "HUBSPOT_DEFINED"), results[0].get("typeId")

        return "HUBSPOT_DEFINED", 3

    # ============================================================
    # ASSOCIATE DEAL WITH CONTACT
    # ============================================================

    def _associate_hubspot_deal_contact(
        self,
        hubspot_deal_id,
        hubspot_contact_id,
    ):
        """
        Liên kết HubSpot Deal với HubSpot Contact qua HubSpot v4 Associations API.
        """
        if not hubspot_deal_id or not hubspot_contact_id:
            return False

        category, association_type_id = self._get_deal_contact_association_type()

        endpoint = (
            f"/crm/v4/objects/deals/{hubspot_deal_id}"
            f"/associations/contacts/{hubspot_contact_id}"
        )

        payload = [
            {
                "associationCategory": category,
                "associationTypeId": association_type_id,
            }
        ]

        response = self._hubspot_request(
            "PUT",
            endpoint,
            payload=payload,
        )

        if not response.ok:
            raise ValueError(
                f"HubSpot Deal-Contact Association Error {response.status_code}: {response.text}"
            )

        return True

    # ============================================================
    # SYNC CONTACT HELPER
    # ============================================================

    def _sync_hubspot_contact(self, hubspot_deal_id):
        """
        Tìm Contact bằng email rồi associate với HubSpot Deal.
        Trả về: (success: bool, warning_message: str or None)
        """
        email = self._get_contact_email()

        if not email:
            _logger.info(
                "Odoo Lead %s không có email. Bỏ qua Contact association.",
                self.id,
            )
            return True, "Odoo Opportunity không có email, bỏ qua liên kết Contact."

        contact = self._find_hubspot_contact_by_email(email)

        if not contact:
            warning_msg = (
                f"Không tìm thấy HubSpot Contact với email '{email}'. "
                "Bỏ qua liên kết Contact."
            )
            _logger.warning("%s (Lead %s)", warning_msg, self.id)
            return True, warning_msg

        contact_id = contact.get("id")

        if not contact_id:
            return True, "HubSpot Contact không có ID hợp lệ."

        self._associate_hubspot_deal_contact(
            hubspot_deal_id,
            contact_id,
        )

        return True, None

    # ============================================================
    # MAIN SYNC METHOD
    # ============================================================

    def _sync_to_hubspot(self):
        """
        Đồng bộ một Odoo CRM Opportunity sang HubSpot Deal.

        Flow:
        1. Set status = pending
        2. Build properties
        3. Search HubSpot Deal bằng odoo_deal_id
        4. Tồn tại -> Update, Chưa tồn tại -> Create
        5. Lưu x_hubspot_deal_id
        6. Tìm Contact qua email và associate với Deal
        7. Đánh dấu success và ghi log/chatter
        """
        self.ensure_one()

        # 1. Đặt trạng thái Pending ban đầu
        self.write(
            {
                "x_hubspot_sync_status": "pending",
                "x_hubspot_sync_error": False,
            }
        )

        try:
            # 2. Build Deal properties
            properties = self._build_hubspot_properties()

            _logger.info(
                "Bắt đầu đồng bộ HubSpot cho Lead %s (%s)",
                self.id,
                self.name,
            )

            # 3. Search existing Deal bằng odoo_deal_id để chống duplicate
            existing = self._find_hubspot_deal_by_odoo_id()
            hubspot_deal_id = False
            action = "CREATED"

            if existing:
                hubspot_deal_id = existing.get("id")
                if not hubspot_deal_id:
                    raise ValueError(
                        "HubSpot Search trả về Deal nhưng không có ID."
                    )
                self._update_hubspot_deal(hubspot_deal_id, properties)
                action = "UPDATED"

            elif self.x_hubspot_deal_id:
                # Fallback nếu tìm kiếm search chưa kịp index nhưng record đã lưu deal_id trước đó
                try:
                    self._update_hubspot_deal(self.x_hubspot_deal_id, properties)
                    hubspot_deal_id = self.x_hubspot_deal_id
                    action = "UPDATED"
                except Exception:
                    # Nếu Deal ID cũ không tồn tại hoặc bị xóa trên HubSpot, tạo mới
                    result = self._create_hubspot_deal(properties)
                    hubspot_deal_id = result.get("id")
                    action = "CREATED"

            else:
                result = self._create_hubspot_deal(properties)
                hubspot_deal_id = result.get("id")
                if not hubspot_deal_id:
                    raise ValueError(
                        "HubSpot Create không trả về Deal ID."
                    )
                action = "CREATED"

            # 4. Lưu lại HubSpot Deal ID
            self.write(
                {
                    "x_hubspot_deal_id": str(hubspot_deal_id),
                }
            )

            # 5. Liên kết Contact (nếu có email)
            contact_warning = False
            try:
                _, contact_warning = self._sync_hubspot_contact(hubspot_deal_id)
            except Exception as contact_error:
                contact_warning = f"Lỗi liên kết Contact: {contact_error}"
                _logger.warning(
                    "Contact association warning cho Lead %s: %s",
                    self.id,
                    contact_error,
                )

            # 6. Đánh dấu Success
            log_msg = f"Đồng bộ thành công lúc {fields.Datetime.now()}.\nAction: {action}\nDeal ID: {hubspot_deal_id}"
            if contact_warning:
                log_msg += f"\nWarning: {contact_warning}"
            
            self.write(
                {
                    "x_hubspot_sync_status": "success",
                    "x_hubspot_sync_date": fields.Datetime.now(),
                    "x_hubspot_sync_error": False,
                    "x_hubspot_sync_log": log_msg,
                }
            )

            _logger.info(
                "HubSpot Deal %s: %s thành công cho Odoo Lead %s",
                hubspot_deal_id,
                action,
                self.id,
            )

            # 7. Ghi nhận thông tin vào Chatter
            message = Markup(
                f"<img src='/sgt_odoo_hubspot_deal_sync/static/src/img/calendar_moon.png' style='width: 20px; height: 20px; vertical-align: middle; margin-right: 5px;'/>"
                f"<b>HubSpot Deal sync thành công!</b><br/>"
                f"<ul>"
                f"<li><b>Action:</b> <span style='color: #017e84;'>{action}</span></li>"
                f"<li><b>Deal ID:</b> <code>{hubspot_deal_id}</code></li>"
                f"</ul>"
            )

            if contact_warning:
                message += Markup(f"<br/>⚠️ <i>Chú ý Contact: {contact_warning}</i>")

            self.message_post(body=message)

            return True

        except Exception as error:
            error_message = str(error)

            _logger.exception(
                "HubSpot sync thất bại cho Odoo Lead %s: %s",
                self.id,
                error_message,
            )

            self.write(
                {
                    "x_hubspot_sync_status": "failed",
                    "x_hubspot_sync_error": error_message,
                    "x_hubspot_sync_log": f"Đồng bộ thất bại lúc {fields.Datetime.now()}.\nLỗi: {error_message}",
                }
            )

            self.message_post(
                body=Markup(
                    f"❌ <b style='color: #dc3545;'>HubSpot Deal sync THẤT BẠI:</b><br/>"
                    f"<div style='padding: 8px; background-color: #f8d7da; color: #721c24; border-radius: 4px; font-family: monospace; font-size: 12px; margin-top: 5px;'>"
                    f"%s"
                    f"</div>"
                ) % error_message
            )

            return False

    # ============================================================
    # MANUAL SYNC BUTTON
    # ============================================================

    def action_sync_hubspot(self):
        """
        Nút bấm Sync HubSpot đưa vào queue chờ Cron xử lý ngầm (Background).
        """
        for lead in self:
            lead.write({
                "x_hubspot_sync_status": "pending",
                "x_hubspot_sync_error": False,
                "x_hubspot_sync_log": f"Đã đưa vào hàng đợi lúc {fields.Datetime.now()}. Chờ cron xử lý...",
            })
            lead.message_post(body=Markup("⏳ <i>Đã đưa vào hàng đợi đồng bộ HubSpot (Cron sẽ xử lý ngầm).</i>"))
            
        # Kích hoạt cron chạy sớm nhất có thể
        cron = self.env.ref("sgt_odoo_hubspot_deal_sync.ir_cron_hubspot_deal_sync", raise_if_not_found=False)
        if cron:
            cron._trigger()

        return True

    # ============================================================
    # CRON METHOD
    # ============================================================

    @api.model
    def _cron_sync_hubspot(self):
        """
        Cron tự động đồng bộ các Opportunity:
        - pending hoặc failed
        - type == 'opportunity'
        - order id asc, limit 20
        """
        deals = self.search(
            [
                (
                    "x_hubspot_sync_status",
                    "in",
                    [
                        "pending",
                        "failed",
                    ],
                ),
                (
                    "type",
                    "=",
                    "opportunity",
                ),
            ],
            order="id asc",
            limit=20,
        )

        _logger.info(
            "HubSpot Cron: tìm thấy %s deals để đồng bộ.",
            len(deals),
        )

        for deal in deals:
            try:
                deal._sync_to_hubspot()
            except Exception:
                _logger.exception(
                    "HubSpot Cron lỗi khi xử lý Lead %s",
                    deal.id,
                )