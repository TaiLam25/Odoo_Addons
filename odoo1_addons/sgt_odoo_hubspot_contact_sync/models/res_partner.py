import hashlib
import json
import logging
import requests
import time
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# Danh sách các trường dữ liệu theo dõi để đồng bộ với HubSpot
TRACKED_SYNC_FIELDS = {
    "name",
    "email",
    "phone",
    "mobile",
    "function",
    "website",
    "country_id",
    "parent_id",
    "company_name",
}


class ResPartner(models.Model):
    _inherit = "res.partner"

    # ============================================================
    # FIELDS CHO ĐỒNG BỘ HUBSPOT
    # ============================================================

    x_hubspot_contact_id = fields.Char(
        string="HubSpot Contact ID",
        index=True,
        copy=False,
        readonly=True,
        help="ID của Contact trên hệ thống HubSpot CRM",
    )

    x_hubspot_sync_status = fields.Selection(
        selection=[
            ("pending", "Pending"),
            ("success", "Success"),
            ("failed", "Failed"),
        ],
        string="HubSpot Sync Status",
        copy=False,
        default=False,
        index=True,
        help="Trạng thái đồng bộ với HubSpot",
    )

    x_hubspot_sync_date = fields.Datetime(
        string="HubSpot Sync Date",
        copy=False,
        readonly=True,
        help="Thời điểm đồng bộ thành công gần nhất",
    )

    x_hubspot_sync_error = fields.Text(
        string="HubSpot Sync Error",
        copy=False,
        readonly=True,
        help="Chi tiết lỗi nếu đồng bộ thất bại",
    )

    x_hubspot_sync_log = fields.Text(
        string="HubSpot Sync Log",
        copy=False,
        readonly=True,
        help="Nhật ký các lần đồng bộ",
    )

    x_hubspot_retry_count = fields.Integer(
        string="HubSpot Retry Count",
        copy=False,
        default=0,
        readonly=True,
        help="Số lần retry khi gặp lỗi tạm thời",
    )

    x_hubspot_synced_hash = fields.Char(
        string="HubSpot Synced Hash",
        copy=False,
        readonly=True,
        help="Hash SHA256 của dữ liệu đồng bộ gần nhất để chống vòng lặp vô hạn",
    )

    mobile = fields.Char(
        string="Mobile Phone",
        help="Số điện thoại di động của liên hệ",
    )

    # ============================================================
    # HELPER METHODS (TOKEN, HEADERS, HASH, MAPPING)
    # ============================================================

    @api.model
    def _get_hubspot_token(self):
        """Lấy Private App Token từ System Parameters."""
        token = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("sgt_hubspot.api_token")
        )
        if not token or not token.strip():
            raise UserError(
                "Chưa cấu hình HubSpot API Token trong System Parameters (sgt_hubspot.api_token)."
            )
        token = token.strip()
        if token.lower().startswith("bearer "):
            token = token[7:].strip()
        return token

    @api.model
    def _get_hubspot_headers(self):
        token = self._get_hubspot_token()
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    @api.model
    def _get_hubspot_base_url(self):
        return "https://api.hubapi.com"

    @classmethod
    def _compute_contact_hash(
        cls,
        firstname="",
        lastname="",
        email="",
        phone="",
        mobile="",
        company="",
        jobtitle="",
        website="",
        country="",
    ):
        """Tạo chuỗi hash SHA256 chuẩn hoá để so sánh thay đổi dữ liệu (chống vòng lặp)."""
        raw = (
            f"{(firstname or '').strip().lower()}|"
            f"{(lastname or '').strip().lower()}|"
            f"{(email or '').strip().lower()}|"
            f"{(phone or '').strip()}|"
            f"{(mobile or '').strip()}|"
            f"{(company or '').strip().lower()}|"
            f"{(jobtitle or '').strip().lower()}|"
            f"{(website or '').strip().lower()}|"
            f"{(country or '').strip().upper()}"
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _prepare_hubspot_properties(self):
        """Chuẩn bị payload properties để gửi lên HubSpot từ bản ghi res.partner hiện tại."""
        self.ensure_one()
        props = {}

        # Tách họ và tên từ trường name của Odoo
        name = (self.name or "").strip()
        if name:
            parts = name.split(" ", 1)
            props["firstname"] = parts[0]
            props["lastname"] = parts[1] if len(parts) > 1 else ""
        else:
            props["firstname"] = "Unknown"
            props["lastname"] = ""

        if self.email:
            props["email"] = self.email.strip().lower()
        if self.phone:
            props["phone"] = self.phone.strip()
        if getattr(self, "mobile", False):
            props["mobilephone"] = self.mobile.strip()

        # Company mapping: ưu tiên parent_id (công ty chủ quản), sau đó company_name
        company_name = ""
        if self.parent_id and self.parent_id.is_company:
            company_name = self.parent_id.name or ""
        elif getattr(self, "company_name", False):
            company_name = self.company_name or ""
        if company_name:
            props["company"] = company_name.strip()

        if self.function:
            props["jobtitle"] = self.function.strip()
        if self.website:
            props["website"] = self.website.strip()
        if self.country_id and self.country_id.code:
            props["country"] = self.country_id.code.strip().upper()

        return props

    def _compute_current_hash(self):
        """Tính hash dữ liệu hiện tại của contact trên Odoo."""
        self.ensure_one()
        name = (self.name or "").strip()
        parts = name.split(" ", 1) if name else ["", ""]
        firstname = parts[0]
        lastname = parts[1] if len(parts) > 1 else ""
        company = (
            self.parent_id.name
            if (self.parent_id and self.parent_id.is_company)
            else (getattr(self, "company_name", "") or "")
        )
        country = self.country_id.code if self.country_id else ""
        return self._compute_contact_hash(
            firstname=firstname,
            lastname=lastname,
            email=self.email or "",
            phone=self.phone or "",
            mobile=getattr(self, "mobile", "") or "",
            company=company,
            jobtitle=self.function or "",
            website=self.website or "",
            country=country,
        )

    # ============================================================
    # OUTBOUND SYNC: ODOO -> HUBSPOT
    # ============================================================

    def _sync_to_hubspot(self):
        """
        Đồng bộ bản ghi res.partner sang HubSpot Contact.
        Xử lý đầy đủ:
        - Chống vòng lặp bằng hash dữ liệu.
        - Tìm theo HubSpot Contact ID nếu có.
        - Tìm theo Email trước khi tạo mới để tránh trùng lặp.
        - Bắt lỗi xác thực (401/403), lỗi dữ liệu (400), rate limit (429), lỗi mạng.
        - Cập nhật trạng thái, ngày, log và chatter.
        """
        self.ensure_one()

        # Không đồng bộ các công ty (is_company=True) qua Contact API
        if self.is_company:
            _logger.info(
                "Bỏ qua đồng bộ HubSpot Contact cho Partner ID %s vì là Company.",
                self.id,
            )
            return False

        # Kiểm tra điều kiện tối thiểu: Phải có ít nhất Email hoặc SĐT hoặc Tên
        if not self.email and not self.phone and not getattr(self, "mobile", False) and not self.name:
            msg = "Contact thiếu cả Email, Số điện thoại và Tên. Không an toàn để đẩy lên HubSpot."
            self._mark_sync_failed(msg, permanent=True)
            return False

        current_hash = self._compute_current_hash()

        # CHỐNG VÒNG LẶP: Nếu đã có HubSpot ID và dữ liệu không thay đổi so với lần sync trước -> Bỏ qua
        if self.x_hubspot_contact_id and self.x_hubspot_synced_hash == current_hash:
            _logger.info(
                "Contact ID %s không thay đổi dữ liệu (Hash trùng khớp). Bỏ qua push HubSpot.",
                self.id,
            )
            return True

        headers = self._get_hubspot_headers()
        base_url = self._get_hubspot_base_url()
        properties = self._prepare_hubspot_properties()

        hs_id = self.x_hubspot_contact_id
        action = None

        try:
            # 1. Nếu đã có HubSpot Contact ID: Thực hiện PATCH cập nhật
            if hs_id:
                patch_url = f"{base_url}/crm/v3/objects/contacts/{hs_id}"
                resp = self._send_request_with_retry(
                    "PATCH", patch_url, headers=headers, json={"properties": properties}
                )

                if resp.status_code in (200, 201):
                    action = "UPDATED"
                elif resp.status_code == 404:
                    # Contact đã bị xoá trên HubSpot -> reset hs_id và tiến hành tìm/tạo lại
                    _logger.warning(
                        "Contact ID %s không tồn tại trên HubSpot (404). Tiến hành tìm lại theo email/tạo mới.",
                        hs_id,
                    )
                    hs_id = False
                else:
                    self._handle_api_error_response(resp)

            # 2. Nếu chưa có HubSpot ID hoặc ID cũ bị 404:
            if not hs_id:
                # 2.1. Tìm kiếm trên HubSpot theo Email trước để chống trùng lặp
                if self.email:
                    search_url = f"{base_url}/crm/v3/objects/contacts/search"
                    search_payload = {
                        "filterGroups": [
                            {
                                "filters": [
                                    {
                                        "propertyName": "email",
                                        "operator": "EQ",
                                        "value": self.email.strip().lower(),
                                    }
                                ]
                            }
                        ]
                    }
                    search_resp = self._send_request_with_retry(
                        "POST", search_url, headers=headers, json=search_payload
                    )
                    if search_resp.status_code == 200:
                        results = search_resp.json().get("results", [])
                        if results:
                            hs_id = results[0]["id"]
                            _logger.info(
                                "Tìm thấy HubSpot Contact %s theo email %s. Cập nhật bản ghi.",
                                hs_id,
                                self.email,
                            )
                            # Cập nhật thông tin mới nhất lên Contact đã tìm thấy
                            patch_url = f"{base_url}/crm/v3/objects/contacts/{hs_id}"
                            patch_resp = self._send_request_with_retry(
                                "PATCH", patch_url, headers=headers, json={"properties": properties}
                            )
                            if patch_resp.status_code not in (200, 201):
                                self._handle_api_error_response(patch_resp)
                            action = "LINKED_AND_UPDATED"

                # 2.2. Nếu vẫn chưa có ID: Tạo mới trên HubSpot
                if not hs_id:
                    create_url = f"{base_url}/crm/v3/objects/contacts"
                    create_resp = self._send_request_with_retry(
                        "POST", create_url, headers=headers, json={"properties": properties}
                    )

                    if create_resp.status_code in (200, 201):
                        hs_id = str(create_resp.json().get("id"))
                        action = "CREATED"
                    elif create_resp.status_code == 409:
                        # HubSpot trả về 409 Conflict (đã tồn tại email)
                        err_data = create_resp.json()
                        existing_id = None
                        # Trích xuất ID từ thông báo lỗi của HubSpot nếu có
                        # e.g. "Contact already exists. Existing ID: 12345"
                        err_msg = err_data.get("message", "")
                        import re
                        m = re.search(r"Existing ID:\s*(\d+)", err_msg)
                        if m:
                            existing_id = m.group(1)
                        if not existing_id and self.email:
                            # Search lại
                            s_resp = self._send_request_with_retry(
                                "POST",
                                f"{base_url}/crm/v3/objects/contacts/search",
                                headers=headers,
                                json={
                                    "filterGroups": [
                                        {
                                            "filters": [
                                                {
                                                    "propertyName": "email",
                                                    "operator": "EQ",
                                                    "value": self.email.strip().lower(),
                                                }
                                            ]
                                        }
                                    ]
                                },
                            )
                            if s_resp.status_code == 200 and s_resp.json().get("results"):
                                existing_id = s_resp.json()["results"][0]["id"]

                        if existing_id:
                            hs_id = str(existing_id)
                            # Patch update
                            self._send_request_with_retry(
                                "PATCH",
                                f"{base_url}/crm/v3/objects/contacts/{hs_id}",
                                headers=headers,
                                json={"properties": properties},
                            )
                            action = "RECOVERED_409_AND_UPDATED"
                        else:
                            self._handle_api_error_response(create_resp)
                    else:
                        self._handle_api_error_response(create_resp)

            if not hs_id:
                raise ValueError("HubSpot API không trả về Contact ID hợp lệ.")

            # Ghi nhận thành công vào Odoo
            now = fields.Datetime.now()
            log_text = (
                f"[{now}] Đồng bộ thành công Odoo → HubSpot\n"
                f"Hành động: {action}\n"
                f"HubSpot Contact ID: {hs_id}"
            )

            # Sử dụng context no_hubspot_sync để không kích hoạt vòng lặp write()
            self.with_context(no_hubspot_sync=True).write(
                {
                    "x_hubspot_contact_id": str(hs_id),
                    "x_hubspot_sync_status": "success",
                    "x_hubspot_sync_date": now,
                    "x_hubspot_sync_error": False,
                    "x_hubspot_sync_log": log_text,
                    "x_hubspot_retry_count": 0,
                    "x_hubspot_synced_hash": current_hash,
                }
            )

            # Ghi nhận vào Chatter nếu có
            if hasattr(self, "message_post"):
                msg_body = Markup(
                    f"<b>Đồng bộ HubSpot Contact thành công!</b><br/>"
                    f"<ul>"
                    f"<li><b>Action:</b> <span style='color: #017e84;'>{action}</span></li>"
                    f"<li><b>HubSpot Contact ID:</b> <code>{hs_id}</code></li>"
                    f"<li><b>Thời điểm:</b> {now}</li>"
                    f"</ul>"
                )
                self.message_post(body=msg_body)

            _logger.info(
                "Đồng bộ thành công Odoo Partner %s -> HubSpot Contact %s (%s)",
                self.id,
                hs_id,
                action,
            )
            return True

        except Exception as error:
            error_message = str(error)
            _logger.exception(
                "Lỗi đồng bộ Odoo Partner %s lên HubSpot: %s", self.id, error_message
            )
            is_permanent = "401" in error_message or "403" in error_message or "400" in error_message
            self._mark_sync_failed(error_message, permanent=is_permanent)
            return False

    def _mark_sync_failed(self, error_message, permanent=False):
        """Ghi nhận lỗi đồng bộ và tăng retry count nếu là lỗi tạm thời."""
        self.ensure_one()
        now = fields.Datetime.now()
        new_retry = self.x_hubspot_retry_count + (0 if permanent else 1)
        log_text = (
            f"[{now}] Đồng bộ thất bại Odoo → HubSpot (Lần {new_retry})\n"
            f"Lỗi: {error_message}"
        )

        vals = {
            "x_hubspot_sync_status": "failed",
            "x_hubspot_sync_error": error_message,
            "x_hubspot_sync_log": log_text,
            "x_hubspot_retry_count": new_retry,
        }
        self.with_context(no_hubspot_sync=True).write(vals)

        if hasattr(self, "message_post"):
            self.message_post(
                body=Markup(
                    f"❌ <b style='color: #dc3545;'>HubSpot Contact sync THẤT BẠI:</b><br/>"
                    f"<div style='padding: 6px 10px; background-color: #f8d7da; color: #721c24; border-radius: 4px; font-family: monospace; font-size: 12px; margin-top: 4px;'>"
                    f"%s"
                    f"</div>"
                )
                % error_message
            )

    @api.model
    def _send_request_with_retry(self, method, url, max_retries=3, **kwargs):
        """
        Gửi HTTP request với cơ chế:
        - Xử lý timeout, connection error.
        - Xử lý Rate Limit 429 và đọc header Retry-After.
        - Retry có giới hạn đối với lỗi tạm thời.
        """
        kwargs.setdefault("timeout", 20)
        for attempt in range(max_retries):
            try:
                resp = requests.request(method, url, **kwargs)
                if resp.status_code == 429:
                    retry_after = int(resp.headers.get("Retry-After", 3 + attempt * 2))
                    _logger.warning(
                        "HubSpot HTTP 429 Rate Limit. Tạm dừng %s giây trước khi retry (lần %s)...",
                        retry_after,
                        attempt + 1,
                    )
                    time.sleep(retry_after)
                    continue

                if resp.status_code in (500, 502, 503, 504) and attempt < max_retries - 1:
                    time.sleep(2 * (attempt + 1))
                    continue

                return resp
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
                if attempt < max_retries - 1:
                    _logger.warning("Lỗi mạng tạm thời (%s). Đang retry lần %s...", e, attempt + 1)
                    time.sleep(2 * (attempt + 1))
                else:
                    raise

        return resp

    def _handle_api_error_response(self, resp):
        """Phân loại và ném lỗi rõ ràng theo HTTP status code của HubSpot."""
        status = resp.status_code
        try:
            err_body = resp.json()
            message = err_body.get("message") or resp.text
        except Exception:
            message = resp.text

        if status in (401, 403):
            raise UserError(
                f"Lỗi xác thực HubSpot (HTTP {status}): Token không hợp lệ hoặc thiếu quyền API crm.objects.contacts. Chi tiết: {message}"
            )
        elif status == 400:
            raise ValueError(f"Dữ liệu gửi lên HubSpot không hợp lệ (HTTP 400): {message}")
        elif status == 429:
            raise ValueError(f"HubSpot Rate Limit vượt ngưỡng (HTTP 429): {message}")
        else:
            raise ValueError(f"HubSpot API trả về mã lỗi HTTP {status}: {message}")

    # ============================================================
    # OVERRIDE CREATE / WRITE (TỰ ĐỘNG KÍCH HOẠT ĐỒNG BỘ ODOO -> HUBSPOT)
    # ============================================================

    @api.model_create_multi
    def create(self, vals_list):
        """Override create để tự động đồng bộ Contact mới lên HubSpot."""
        records = super(ResPartner, self).create(vals_list)

        # Bỏ qua nếu đang trong luồng đồng bộ từ HubSpot hoặc import/cài đặt
        if (
            self.env.context.get("from_hubspot_sync")
            or self.env.context.get("no_hubspot_sync")
            or self.env.context.get("install_mode")
        ):
            return records

        for partner in records:
            if partner.is_company:
                continue

            # Nếu có thông tin liên hệ (email hoặc phone hoặc mobile)
            if partner.email or partner.phone or getattr(partner, "mobile", False):
                # Nếu tạo đơn lẻ trên giao diện: thử đồng bộ ngay
                if len(records) == 1:
                    try:
                        partner.with_context(no_hubspot_sync=True)._sync_to_hubspot()
                    except Exception as e:
                        _logger.warning(
                            "Tự động đẩy Contact mới %s lên HubSpot thất bại: %s",
                            partner.id,
                            e,
                        )
                else:
                    # Nếu tạo hàng loạt (batch import): đánh dấu pending để cron đẩy ngầm
                    partner.with_context(no_hubspot_sync=True).write(
                        {"x_hubspot_sync_status": "pending"}
                    )

        return records

    def write(self, vals):
        """Override write để tự động cập nhật thay đổi lên HubSpot khi có sửa đổi dữ liệu."""
        # Bỏ qua nếu đang trong luồng đồng bộ từ HubSpot hoặc tắt sync
        if (
            self.env.context.get("from_hubspot_sync")
            or self.env.context.get("no_hubspot_sync")
            or self.env.context.get("install_mode")
        ):
            return super(ResPartner, self).write(vals)

        # Kiểm tra xem có trường dữ liệu theo dõi nào bị sửa đổi không
        changed_sync_fields = set(vals.keys()) & TRACKED_SYNC_FIELDS

        res = super(ResPartner, self).write(vals)

        if not changed_sync_fields:
            return res

        for partner in self:
            if partner.is_company:
                continue

            # Tính toán hash mới để kiểm tra xem dữ liệu thực sự có đổi không
            new_hash = partner._compute_current_hash()
            if partner.x_hubspot_synced_hash == new_hash and partner.x_hubspot_contact_id:
                # Dữ liệu thực tế giống hệt dữ liệu đã đồng bộ trước đó -> bỏ qua để chống vòng lặp
                continue

            if len(self) == 1:
                try:
                    partner.with_context(no_hubspot_sync=True)._sync_to_hubspot()
                except Exception as e:
                    _logger.warning(
                        "Tự động cập nhật Contact %s lên HubSpot thất bại: %s",
                        partner.id,
                        e,
                    )
            else:
                # Đánh dấu pending cho cron xử lý hàng loạt
                partner.with_context(no_hubspot_sync=True).write(
                    {"x_hubspot_sync_status": "pending"}
                )

        return res

    # ============================================================
    # INBOUND SYNC: HUBSPOT -> ODOO
    # ============================================================

    @api.model
    def _cron_sync_hubspot_contacts(self):
        """
        Cron job tự động đồng bộ Contact từ HubSpot về Odoo theo cơ chế Incremental Polling.
        Lưu checkpoint thời gian (lastmodifieddate) vào ir.config_parameter.
        """
        token = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("sgt_hubspot.api_token")
        )
        if not token:
            _logger.error("Chưa cấu hình sgt_hubspot.api_token. Dừng đồng bộ Contact.")
            return

        checkpoint_str = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("sgt_hubspot.contact_sync_checkpoint")
        )
        last_modified = int(checkpoint_str) if checkpoint_str else None

        _logger.info(
            "Bắt đầu đồng bộ HubSpot Contacts (Incremental từ checkpoint: %s)",
            last_modified,
        )

        base_url = "https://api.hubapi.com/crm/v3/objects/contacts/search"
        headers = self._get_hubspot_headers()

        properties = [
            "firstname",
            "lastname",
            "phone",
            "mobilephone",
            "email",
            "company",
            "jobtitle",
            "website",
            "country",
            "lastmodifieddate",
        ]

        after = None
        max_timestamp_in_batch = 0
        stats = {
            "read": 0,
            "created": 0,
            "updated": 0,
            "unchanged": 0,
            "ambiguous": 0,
            "skipped": 0,
            "error": 0,
        }

        while True:
            payload = {
                "properties": properties,
                "limit": 100,
                "sorts": [{"propertyName": "lastmodifieddate", "direction": "ASCENDING"}],
            }

            if last_modified:
                payload["filterGroups"] = [
                    {
                        "filters": [
                            {
                                "propertyName": "lastmodifieddate",
                                "operator": "GT",
                                "value": str(last_modified),
                            }
                        ]
                    }
                ]

            if after:
                payload["after"] = after

            try:
                resp = self._send_request_with_retry(
                    "POST", base_url, headers=headers, json=payload
                )
                if resp.status_code != 200:
                    _logger.error("Lỗi khi tìm kiếm Contacts trên HubSpot: %s", resp.text)
                    break
                data = resp.json()
            except Exception as e:
                _logger.error("Ngoại lệ khi gọi HubSpot API: %s", e)
                break

            results = data.get("results", [])
            if not results:
                break

            for hs_contact in results:
                stats["read"] += 1
                try:
                    result_type = self._process_single_hubspot_contact(hs_contact)
                    if result_type in stats:
                        stats[result_type] += 1

                    # Cập nhật checkpoint timestamp
                    lastmod_str = hs_contact.get("properties", {}).get("lastmodifieddate")
                    if lastmod_str:
                        if "T" in lastmod_str:
                            import datetime

                            try:
                                dt = datetime.datetime.fromisoformat(
                                    lastmod_str.replace("Z", "+00:00")
                                )
                                lastmod = int(dt.timestamp() * 1000)
                            except Exception:
                                lastmod = 0
                        else:
                            lastmod = int(lastmod_str)

                        if lastmod > max_timestamp_in_batch:
                            max_timestamp_in_batch = lastmod

                except Exception as e:
                    _logger.error(
                        "Lỗi khi xử lý HubSpot Contact %s: %s",
                        hs_contact.get("id"),
                        e,
                    )
                    stats["error"] += 1

            if max_timestamp_in_batch > 0:
                overlap_ts = max(0, max_timestamp_in_batch - 1000)
                self.env["ir.config_parameter"].sudo().set_param(
                    "sgt_hubspot.contact_sync_checkpoint", str(overlap_ts)
                )

            paging = data.get("paging", {})
            after = paging.get("next", {}).get("after")
            if not after:
                break

        _logger.info("Kết thúc đồng bộ HubSpot Contacts. Thống kê: %s", stats)

    @api.model
    def _process_single_hubspot_contact(self, hs_contact):
        """
        Xử lý 1 bản ghi Contact từ HubSpot về Odoo.
        Tuân thủ:
        1. Chống trùng lặp theo thứ tự: HubSpot ID -> Email chuẩn hoá.
        2. Nếu trùng nhiều bản ghi: log warning và bỏ qua (không tự gộp/xoá).
        3. Chống ghi đè dữ liệu rỗng: Không ghi đè trường có dữ liệu bằng chuỗi rỗng nếu HubSpot rỗng.
        4. Chống vòng lặp vô hạn: Dùng context from_hubspot_sync và so sánh hash dữ liệu trước khi ghi.
        5. Map company phù hợp vào parent_id.
        """
        hs_id = str(hs_contact.get("id"))
        props = hs_contact.get("properties", {})

        firstname = (props.get("firstname") or "").strip()
        lastname = (props.get("lastname") or "").strip()
        name = f"{firstname} {lastname}".strip()
        email = (props.get("email") or "").strip().lower() or False
        phone = (props.get("phone") or "").strip() or False
        mobilephone = (props.get("mobilephone") or "").strip() or False
        company_str = (props.get("company") or "").strip() or False
        jobtitle = (props.get("jobtitle") or "").strip() or False
        website = (props.get("website") or "").strip() or False
        country_code = (props.get("country") or "").strip().upper() or False

        if not name:
            name = email.split("@")[0] if email else "Unknown Contact"

        # Tính toán hash của dữ liệu đến từ HubSpot
        incoming_hash = self._compute_contact_hash(
            firstname=firstname,
            lastname=lastname,
            email=email or "",
            phone=phone or "",
            mobile=mobilephone or "",
            company=company_str or "",
            jobtitle=jobtitle or "",
            website=website or "",
            country=country_code or "",
        )

        # ----------------------------------------------------
        # BƯỚC 1: XÁC ĐỊNH BẢN GHI ODOO (CHỐNG TRÙNG LẶP)
        # ----------------------------------------------------
        partner = False

        # 1.1 Tìm theo HubSpot Contact ID đã liên kết
        partners_by_id = self.with_context(active_test=False).search(
            [("x_hubspot_contact_id", "=", hs_id), ("is_company", "=", False)]
        )
        if len(partners_by_id) > 1:
            _logger.warning(
                "Phát hiện %s Contact Odoo cùng liên kết HubSpot ID %s. Không tự động gộp/sửa để tránh rủi ro dữ liệu.",
                len(partners_by_id),
                hs_id,
            )
            return "ambiguous"
        elif len(partners_by_id) == 1:
            partner = partners_by_id[0]

        # 1.2 Nếu chưa tìm thấy theo ID, tìm theo Email chuẩn hoá
        if not partner and email:
            partners_by_email = self.with_context(active_test=False).search(
                [("email", "=ilike", email), ("is_company", "=", False)]
            )
            if len(partners_by_email) > 1:
                _logger.warning(
                    "Phát hiện %s Contact Odoo có cùng email '%s' khi đồng bộ HubSpot ID %s. Không tự động gộp.",
                    len(partners_by_email),
                    email,
                    hs_id,
                )
                return "ambiguous"
            elif len(partners_by_email) == 1:
                partner = partners_by_email[0]

        # ----------------------------------------------------
        # BƯỚC 2: XỬ LÝ LIÊN KẾT CÔNG TY (COMPANY MAPPING)
        # ----------------------------------------------------
        parent_company_id = False
        if company_str:
            company_rec = self.env["res.partner"].sudo().search(
                [("name", "=ilike", company_str), ("is_company", "=", True)],
                limit=1,
            )
            if not company_rec:
                # Tạo bản ghi công ty mới trong Odoo nếu chưa tồn tại
                company_rec = self.env["res.partner"].sudo().with_context(
                    from_hubspot_sync=True, no_hubspot_sync=True
                ).create({"name": company_str, "is_company": True})
            parent_company_id = company_rec.id

        country_id = False
        if country_code and len(country_code) == 2:
            c = self.env["res.country"].search([("code", "=", country_code)], limit=1)
            if c:
                country_id = c.id

        now = fields.Datetime.now()

        # ----------------------------------------------------
        # BƯỚC 3: CẬP NHẬT HOẶC TẠO MỚI (CHỐNG VÒNG LẶP & CHỐNG GHI ĐÈ RỖNG)
        # ----------------------------------------------------
        if partner:
            # So sánh hash: nếu dữ liệu đồng bộ đã trùng khớp hoàn toàn -> không làm gì
            if partner.x_hubspot_synced_hash == incoming_hash and partner.x_hubspot_contact_id == hs_id:
                return "unchanged"

            # Chỉ cập nhật các trường khi HubSpot thực sự có giá trị (không ghi đè chuỗi rỗng)
            vals_to_update = {}

            if name and name != "Unknown Contact" and partner.name != name:
                vals_to_update["name"] = name
            if email and partner.email != email:
                vals_to_update["email"] = email
            if phone and partner.phone != phone:
                vals_to_update["phone"] = phone
            if mobilephone and getattr(partner, "mobile", False) != mobilephone:
                vals_to_update["mobile"] = mobilephone
            if parent_company_id and partner.parent_id.id != parent_company_id:
                vals_to_update["parent_id"] = parent_company_id
            if jobtitle and partner.function != jobtitle:
                vals_to_update["function"] = jobtitle
            if website and partner.website != website:
                vals_to_update["website"] = website
            if country_id and partner.country_id.id != country_id:
                vals_to_update["country_id"] = country_id

            # Nếu không có trường dữ liệu nào cần thay đổi và đã liên kết ID -> Dữ liệu không đổi (unchanged)
            if not vals_to_update and partner.x_hubspot_contact_id == hs_id:
                return "unchanged"

            vals_to_update["x_hubspot_contact_id"] = hs_id
            vals_to_update["x_hubspot_sync_status"] = "success"
            vals_to_update["x_hubspot_sync_date"] = now
            vals_to_update["x_hubspot_sync_error"] = False

            # Ghi với context from_hubspot_sync=True để triệt tiêu vòng lặp
            partner.with_context(from_hubspot_sync=True, no_hubspot_sync=True).write(
                vals_to_update
            )
            # Cập nhật hash sau khi ghi nhận thay đổi
            partner.with_context(no_hubspot_sync=True).x_hubspot_synced_hash = partner._compute_current_hash()
            return "updated"

        else:
            # Kiểm tra an toàn trước khi tạo mới: phải có Email hoặc SĐT hoặc Tên hợp lệ
            if not email and not phone and not mobilephone and name == "Unknown Contact":
                _logger.warning(
                    "HubSpot Contact ID %s không đủ thông tin an toàn (thiếu email, SĐT, tên). Bỏ qua tạo bản ghi.",
                    hs_id,
                )
                return "skipped"

            new_vals = {
                "name": name,
                "is_company": False,
                "x_hubspot_contact_id": hs_id,
                "x_hubspot_sync_status": "success",
                "x_hubspot_sync_date": now,
                "x_hubspot_synced_hash": incoming_hash,
                "x_hubspot_sync_error": False,
                "x_hubspot_sync_log": f"[{now}] Tạo mới từ HubSpot Contact ID {hs_id}",
            }
            if email:
                new_vals["email"] = email
            if phone:
                new_vals["phone"] = phone
            if mobilephone:
                new_vals["mobile"] = mobilephone
            if parent_company_id:
                new_vals["parent_id"] = parent_company_id
            if jobtitle:
                new_vals["function"] = jobtitle
            if website:
                new_vals["website"] = website
            if country_id:
                new_vals["country_id"] = country_id

            # Tạo mới với context from_hubspot_sync=True
            self.with_context(from_hubspot_sync=True, no_hubspot_sync=True).create(new_vals)
            return "created"

    # ============================================================
    # MANUAL ACTIONS & CRON METHODS
    # ============================================================

    def action_sync_to_hubspot(self):
        """Nút bấm thủ công trên giao diện: Đẩy bản ghi sang HubSpot."""
        self.ensure_one()
        success = self._sync_to_hubspot()
        if success:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": "Thành công",
                    "message": f"Đã đồng bộ Contact '{self.name}' lên HubSpot!",
                    "type": "success",
                    "sticky": False,
                },
            }
        else:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": "Thất bại",
                    "message": f"Lỗi đồng bộ: {self.x_hubspot_sync_error or 'Kiểm tra lại log.'}",
                    "type": "danger",
                    "sticky": True,
                },
            }

    def action_pull_from_hubspot(self):
        """Nút bấm thủ công trên giao diện: Kéo dữ liệu mới nhất từ HubSpot về Odoo."""
        self.ensure_one()
        if not self.x_hubspot_contact_id:
            raise UserError("Contact này chưa được liên kết với HubSpot Contact ID.")

        headers = self._get_hubspot_headers()
        base_url = self._get_hubspot_base_url()
        url = (
            f"{base_url}/crm/v3/objects/contacts/{self.x_hubspot_contact_id}?"
            f"properties=firstname,lastname,email,phone,mobilephone,company,jobtitle,website,country,lastmodifieddate"
        )

        resp = self._send_request_with_retry("GET", url, headers=headers)
        if resp.status_code == 200:
            hs_data = resp.json()
            res = self._process_single_hubspot_contact(hs_data)
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": "Thành công",
                    "message": f"Đã cập nhật dữ liệu từ HubSpot ({res})!",
                    "type": "success",
                    "sticky": False,
                },
            }
        elif resp.status_code == 404:
            raise UserError(f"Contact ID {self.x_hubspot_contact_id} không tồn tại trên HubSpot.")
        else:
            self._handle_api_error_response(resp)

    @api.model
    def _cron_push_pending_to_hubspot(self):
        """Cron định kỳ quét các Contact đang ở trạng thái pending hoặc failed (retry < 5) để đẩy lên HubSpot."""
        pending_partners = self.search(
            [
                ("is_company", "=", False),
                ("x_hubspot_sync_status", "in", ["pending", "failed"]),
                ("x_hubspot_retry_count", "<", 5),
            ],
            limit=50,
            order="write_date desc",
        )
        _logger.info("Cron push pending: Tìm thấy %s contacts để đồng bộ.", len(pending_partners))
        for p in pending_partners:
            try:
                p._sync_to_hubspot()
            except Exception as e:
                _logger.error("Lỗi khi push pending contact %s: %s", p.id, e)

    @api.model
    def _cron_push_all_to_hubspot(self):
        """Cron đẩy toàn bộ Contact Odoo lên HubSpot bằng Batch API (tái sử dụng từ Task 16)."""
        token = self.env["ir.config_parameter"].sudo().get_param("sgt_hubspot.api_token")
        if not token:
            _logger.error("Chưa cấu hình Token (sgt_hubspot.api_token). Dừng push all.")
            return

        headers = self._get_hubspot_headers()

        # 1. Fetch tất cả Email từ HubSpot để build map (email -> id)
        _logger.info("Đang tải danh sách ID từ HubSpot để map...")
        hs_email_map = {}
        fetch_url = "https://api.hubapi.com/crm/v3/objects/contacts?limit=100&properties=email"
        after = None
        while True:
            url = f"{fetch_url}&after={after}" if after else fetch_url
            resp = self._send_request_with_retry("GET", url, headers=headers)
            if resp.status_code != 200:
                _logger.error("Lỗi fetch HS: %s", resp.text)
                break

            data = resp.json()
            for r in data.get("results", []):
                hs_id = r.get("id")
                em = r.get("properties", {}).get("email")
                if hs_id and em:
                    hs_email_map[em.lower()] = hs_id

            after = data.get("paging", {}).get("next", {}).get("after")
            if not after:
                break

        _logger.info("Đã map được %s emails từ HubSpot.", len(hs_email_map))

        # 2. Quét Odoo Contacts cá nhân
        partners = self.search(
            [
                ("is_company", "=", False),
                "|",
                ("email", "!=", False),
                ("phone", "!=", False),
            ]
        )
        _logger.info("Bắt đầu chuẩn bị %s Contacts Odoo để push...", len(partners))

        create_inputs_dict = {}
        update_inputs_dict = {}
        partner_create_map = {}
        partner_update_map = {}

        for partner in partners:
            props = partner._prepare_hubspot_properties()
            hs_id = partner.x_hubspot_contact_id

            if hs_id and hs_id not in hs_email_map.values():
                hs_id = False
                partner.with_context(no_hubspot_sync=True).x_hubspot_contact_id = False

            if not hs_id and partner.email and partner.email.lower() in hs_email_map:
                hs_id = hs_email_map[partner.email.lower()]
                partner.with_context(no_hubspot_sync=True).x_hubspot_contact_id = hs_id

            if hs_id:
                update_inputs_dict[hs_id] = {"id": hs_id, "properties": props}
                partner_update_map[hs_id] = partner
            else:
                em = partner.email.lower() if partner.email else None
                key = em if em else f"no_email_{partner.id}"
                create_inputs_dict[key] = {"properties": props}
                partner_create_map[len(create_inputs_dict) - 1] = partner

        update_inputs = list(update_inputs_dict.values())
        create_inputs = list(create_inputs_dict.values())

        def chunker(seq, size):
            return (seq[pos:pos + size] for pos in range(0, len(seq), size))

        now = fields.Datetime.now()

        # Batch Update
        if update_inputs:
            url_update = "https://api.hubapi.com/crm/v3/objects/contacts/batch/update"
            for chunk in chunker(update_inputs, 100):
                resp = self._send_request_with_retry(
                    "POST", url_update, headers=headers, json={"inputs": chunk}
                )
                if resp.status_code in (200, 201, 207):
                    for item in chunk:
                        uid = item["id"]
                        if uid in partner_update_map:
                            p = partner_update_map[uid]
                            p.with_context(no_hubspot_sync=True).write(
                                {
                                    "x_hubspot_sync_status": "success",
                                    "x_hubspot_sync_date": now,
                                    "x_hubspot_synced_hash": p._compute_current_hash(),
                                    "x_hubspot_sync_error": False,
                                }
                            )

        # Batch Create
        if create_inputs:
            url_create = "https://api.hubapi.com/crm/v3/objects/contacts/batch/create"
            for chunk_idx, chunk in enumerate(chunker(create_inputs, 100)):
                resp = self._send_request_with_retry(
                    "POST", url_create, headers=headers, json={"inputs": chunk}
                )
                if resp.status_code in (200, 201, 207):
                    results = resp.json().get("results", [])
                    for i, res in enumerate(results):
                        original_idx = chunk_idx * 100 + i
                        if original_idx in partner_create_map:
                            p = partner_create_map[original_idx]
                            p.with_context(no_hubspot_sync=True).write(
                                {
                                    "x_hubspot_contact_id": str(res.get("id")),
                                    "x_hubspot_sync_status": "success",
                                    "x_hubspot_sync_date": now,
                                    "x_hubspot_synced_hash": p._compute_current_hash(),
                                    "x_hubspot_sync_error": False,
                                }
                            )

        _logger.info("Hoàn tất đẩy toàn bộ Contacts lên HubSpot bằng batch.")
