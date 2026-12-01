import logging
from odoo import api, fields, models, _
from odoo.exceptions import UserError
from .odoo2_client import (
    Odoo2Client,
    Odoo2ClientError,
    Odoo2ConnectionError,
    Odoo2AuthError,
    Odoo2ValidationError,
)

_logger = logging.getLogger(__name__)


class CrmLead(models.Model):
    _inherit = "crm.lead"

    odoo1_partner_id = fields.Many2one(
        "res.partner",
        string="Contact Odoo1",
        readonly=True,
    )

    odoo2_partner_id = fields.Integer(
        string="Contact Odoo2 ID",
        readonly=True,
    )

    sync_status = fields.Selection(
        [
            ("not_synced", "Chưa đồng bộ"),
            ("pending", "Đang đồng bộ"),
            ("success", "Thành công"),
            ("failed", "Thất bại"),
        ],
        string="Sync Status",
        default="not_synced",
        readonly=True,
    )

    sync_message = fields.Text(
        string="Sync Message",
        readonly=True,
    )

    sync_date = fields.Datetime(
        string="Sync Date",
        readonly=True,
    )

    # -------------------------------------------------------------------------
    # Task 7: Custom Fields for Mapping Odoo1 -> Odoo2
    # -------------------------------------------------------------------------
    x_firstname = fields.Char(string="First Name")
    x_lastname = fields.Char(string="Last Name")
    x_mobilephone = fields.Char(string="Mobile Phone")
    x_jobtitle = fields.Char(string="Job Title Custom")
    x_website = fields.Char(string="Website Custom")
    x_salutation = fields.Char(string="Salutation")
    x_country = fields.Char(string="Country Custom")
    x_getfly_id = fields.Char(string="Getfly ID")
    x_notes = fields.Text(string="Notes Custom")
    x_product_category = fields.Char(string="Product Category")
    x_product_details = fields.Text(string="Product Details")
    x_fb_industry = fields.Char(string="FB Industry")
    x_url_zalo_group = fields.Char(string="URL Zalo Group")
    x_url_whatsapp_group = fields.Char(string="URL WhatsApp Group")
    x_url_fb_profile = fields.Char(string="URL FB Profile")
    x_type_contact = fields.Char(string="Type Contact")
    BD = fields.Char(string="BD")
    x_event = fields.Char(string="Event")
    x_event_location = fields.Char(string="Event Location")
    x_email_report = fields.Char(string="Email Report")

    # -------------------------------------------------------------------------
    # Configuration & Client Helpers
    # -------------------------------------------------------------------------

    def _get_remote_config(self):
        """Retrieve active Odoo 2 remote configuration."""
        config = self.env["sgt.remote.odoo"].search(
            [("active", "=", True)],
            limit=1,
        )
        if not config:
            raise UserError(
                _("Chưa cấu hình Odoo2 trong sgt.remote.odoo hoặc cấu hình chưa được kích hoạt (Active).")
            )
        return config

    def _get_odoo2_client(self, config=None):
        """Instantiate Odoo2Client with active configuration."""
        if not config:
            config = self._get_remote_config()
        return Odoo2Client(
            url=config.url,
            database=config.database,
            username=config.username,
            password=config.password,
            timeout=config.timeout or 15,
        )

    # -------------------------------------------------------------------------
    # Mapping Definitions & Validation (Task 6 & Task 7)
    # -------------------------------------------------------------------------

    @api.model
    def _get_sync_mapping_rules(self):
        """
        Define mapping rules from crm.lead to res.partner (Task 6 & Task 7).
        """
        rules = [
            # Standard Core Fields (Task 6)
            {
                "name": "Contact Name",
                "source_field": "contact_name",
                "target_field": "name",
                "required": True,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Phone",
                "source_field": "phone",
                "target_field": "phone",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Email",
                "source_field": "email_from",
                "target_field": "email",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Job Title",
                "source_field": "function",
                "target_field": "function",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Website",
                "source_field": "website",
                "target_field": "website",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Notes",
                "source_field": "description",
                "target_field": "comment",
                "required": False,
                "is_relation": None,
                "type": "text",
            },
            {
                "name": "Street",
                "source_field": "street",
                "target_field": "street",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Street 2",
                "source_field": "street2",
                "target_field": "street2",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "City",
                "source_field": "city",
                "target_field": "city",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Zip",
                "source_field": "zip",
                "target_field": "zip",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Country",
                "source_field": "country_id",
                "target_field": "country_id",
                "required": False,
                "is_relation": "country",
                "type": "many2one",
            },
            {
                "name": "State",
                "source_field": "state_id",
                "target_field": "state_id",
                "required": False,
                "is_relation": "state",
                "type": "many2one",
            },
            {
                "name": "BD / Salesperson",
                "source_field": "user_id",
                "target_field": "user_id",
                "required": False,
                "is_relation": "user",
                "type": "many2one",
            },
            # Task 7 Custom Fields
            {
                "name": "First Name",
                "source_field": "x_firstname",
                "target_field": "x_custome_fields_firstname",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Last Name",
                "source_field": "x_lastname",
                "target_field": "x_custome_fields_lastname",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Mobile Phone",
                "source_field": "x_mobilephone",
                "target_field": "x_custome_fields_mobilephone",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Job Title Custom",
                "source_field": "x_jobtitle",
                "target_field": "x_custome_fields_jobtitle",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Website Custom",
                "source_field": "x_website",
                "target_field": "x_website",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Salutation",
                "source_field": "x_salutation",
                "target_field": "x_custome_fields_salutation",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Country Custom",
                "source_field": "x_country",
                "target_field": "x_custome_fields_sgt_country",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Getfly ID",
                "source_field": "x_getfly_id",
                "target_field": "x_id",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Notes Custom",
                "source_field": "x_notes",
                "target_field": "x_custome_fields_notes",
                "required": False,
                "is_relation": None,
                "type": "text",
            },
            {
                "name": "Product Category",
                "source_field": "x_product_category",
                "target_field": "x_custome_fields_product_category",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Product Details",
                "source_field": "x_product_details",
                "target_field": "x_custome_fields_product_details",
                "required": False,
                "is_relation": None,
                "type": "text",
            },
            {
                "name": "FB Industry",
                "source_field": "x_fb_industry",
                "target_field": "x_custome_fields_fb_industry",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "URL Zalo Group",
                "source_field": "x_url_zalo_group",
                "target_field": "x_custome_fields_url_zalo_group",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "URL WhatsApp Group",
                "source_field": "x_url_whatsapp_group",
                "target_field": "x_custome_fields_url_whatsapp_group",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "URL FB Profile",
                "source_field": "x_url_fb_profile",
                "target_field": "x_custome_fields_url_fb_profile",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Type Contact",
                "source_field": "x_type_contact",
                "target_field": "x_custome_fields_type_contact",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "BD Custom",
                "source_field": "BD",
                "target_field": "x_expo",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Event",
                "source_field": "x_event",
                "target_field": "x_custome_fields_event",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Event Location",
                "source_field": "x_event_location",
                "target_field": "x_custome_fields_event_location",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
            {
                "name": "Email Report",
                "source_field": "x_email_report",
                "target_field": "x_custome_fields_email_report",
                "required": False,
                "is_relation": None,
                "type": "char",
            },
        ]

        # Dynamically append user-created custom fields from sgt.sync.custom.field
        if "sgt.sync.custom.field" in self.env:
            try:
                dynamic_fields = self.env["sgt.sync.custom.field"].search([("active", "=", True)])
                existing_targets = {r["target_field"] for r in rules}
                for df in dynamic_fields:
                    if df.remote_field_name not in existing_targets:
                        rules.append({
                            "name": df.field_description,
                            "source_field": df.name,
                            "target_field": df.remote_field_name,
                            "required": df.required,
                            "is_relation": None,
                            "type": df.ttype,
                        })
            except Exception as err:
                _logger.warning("Could not load dynamic custom fields: %s", err)

        return rules

    def _validate_sync_mapping(self, client, auto_create_missing=True):
        """
        Validate field existence and type compatibility between Odoo 1 and Odoo 2.
        Task 7 Requirements:
        - Map đúng kiểu dữ liệu
        - Field thiếu phải phát hiện
        - Không làm hỏng sync nếu field optional không có
        - Task 7 Advanced: Tự tạo custom field remote nếu thiếu
        """
        source_meta = self.env["crm.lead"].fields_get()
        target_meta = client.fields_get("res.partner")
        rules = self._get_sync_mapping_rules()

        is_valid, valid_mappings, errors, missing = Odoo2Client.validate_mapping(
            source_meta, target_meta, rules
        )

        # Advanced Requirement Task 7: Auto-create missing custom fields on Odoo 2
        if auto_create_missing and missing:
            remote_missing = [
                m for m in missing
                if m.get("model") == "Odoo 2" and str(m.get("field", "")).startswith("x_")
            ]
            if remote_missing:
                created = client.ensure_missing_custom_fields(remote_missing, model="res.partner")
                if created:
                    _logger.info("[SYNC] Auto-created %d remote custom fields on Odoo 2: %s", len(created), created)
                    # Re-fetch target fields metadata
                    target_meta = client.fields_get("res.partner")
                    is_valid, valid_mappings, errors, missing = Odoo2Client.validate_mapping(
                        source_meta, target_meta, rules
                    )

        return is_valid, valid_mappings, errors, missing

    # -------------------------------------------------------------------------
    # Local Partner Management (Odoo 1)
    # -------------------------------------------------------------------------

    def _prepare_local_partner_values(self):
        """Prepare values to create or update local res.partner on Odoo 1."""
        self.ensure_one()

        # Handle name composition from first & last name if contact_name is empty
        composed_name = f"{self.x_firstname or ''} {self.x_lastname or ''}".strip()
        name = (
            self.contact_name
            or self.partner_name
            or composed_name
            or self.name
            or "Unknown Contact"
        )

        values = {
            "name": name,
            "is_company": False if (self.contact_name or composed_name) else (True if self.partner_name else False),
        }

        email = self.email_from or self.x_email_report
        if email:
            values["email"] = email.strip()

        phone = self.phone or self.x_mobilephone
        if phone:
            values["phone"] = phone.strip()

        function = self.function or self.x_jobtitle
        if function:
            values["function"] = function

        website = self.website or self.x_website
        if website:
            values["website"] = website

        notes = self.description or self.x_notes
        if notes:
            values["comment"] = str(notes)

        if self.street:
            values["street"] = self.street
        if self.street2:
            values["street2"] = self.street2
        if self.city:
            values["city"] = self.city
        if self.zip:
            values["zip"] = self.zip
        if self.country_id:
            values["country_id"] = self.country_id.id
        if self.state_id:
            values["state_id"] = self.state_id.id
        if self.user_id:
            values["user_id"] = self.user_id.id

        return values

    def _find_local_partner(self):
        """
        Search for existing local partner.
        Task 6 Mandatory: 'tìm Contact theo phone' (search phone/mobile first, then email).
        """
        self.ensure_one()
        Partner = self.env["res.partner"]

        # 1. Search by Phone / Mobile first (Task 6 requirement)
        phone = (self.phone or self.x_mobilephone or "").strip()
        if phone:
            domain = [("phone", "=", phone)]
            if "mobile" in Partner._fields:
                domain = ["|", ("phone", "=", phone), ("mobile", "=", phone)]
            partner = Partner.search(domain, limit=1)
            if partner:
                _logger.info("[SYNC-LOCAL] Found existing partner by phone '%s' -> ID %s", phone, partner.id)
                return partner

        # 2. Search by Email
        email = (self.email_from or self.x_email_report or "").strip()
        if email:
            partner = Partner.search([("email", "=ilike", email)], limit=1)
            if partner:
                _logger.info("[SYNC-LOCAL] Found existing partner by email '%s' -> ID %s", email, partner.id)
                return partner

        return Partner.browse()

    def _create_or_update_local_partner(self):
        """Create or update Contact on Odoo 1."""
        self.ensure_one()
        Partner = self.env["res.partner"]
        values = self._prepare_local_partner_values()

        # If lead already linked to a local partner, update that partner
        if self.odoo1_partner_id:
            self.odoo1_partner_id.write(values)
            return self.odoo1_partner_id

        # Search for duplicate
        partner = self._find_local_partner()
        if partner:
            partner.write(values)
            return partner

        # Create new
        return Partner.create(values)

    # -------------------------------------------------------------------------
    # Remote Partner Preparation (Odoo 2)
    # -------------------------------------------------------------------------

    def _prepare_remote_partner_values(self, client, valid_mappings=None):
        """Prepare values to send to Odoo 2 via XML-RPC (Standard & Task 7 Custom)."""
        self.ensure_one()

        composed_name = f"{self.x_firstname or ''} {self.x_lastname or ''}".strip()
        name = (
            self.contact_name
            or self.partner_name
            or composed_name
            or self.name
            or "Unknown Contact"
        )

        values = {
            "name": name,
            "is_company": False if (self.contact_name or composed_name) else (True if self.partner_name else False),
        }

        phone = self.phone or self.x_mobilephone
        if phone:
            values["phone"] = phone.strip()

        email = self.email_from or self.x_email_report
        if email:
            values["email"] = email.strip()

        function = self.function or self.x_jobtitle
        if function:
            values["function"] = function

        website = self.website or self.x_website
        if website:
            values["website"] = website

        notes = self.description or self.x_notes
        if notes:
            values["comment"] = str(notes)

        if self.street:
            values["street"] = self.street
        if self.street2:
            values["street2"] = self.street2
        if self.city:
            values["city"] = self.city
        if self.zip:
            values["zip"] = self.zip

        # Resolve relational IDs on remote Odoo 2
        if self.country_id and self.country_id.code:
            remote_country_id = client.resolve_country_id(self.country_id.code)
            if remote_country_id:
                values["country_id"] = remote_country_id

        if self.state_id and self.state_id.code:
            country_code = self.country_id.code if self.country_id else None
            remote_state_id = client.resolve_state_id(self.state_id.code, country_code)
            if remote_state_id:
                values["state_id"] = remote_state_id

        if self.user_id:
            remote_user_id = client.resolve_salesperson_id(self.user_id.login, self.user_id.email)
            if remote_user_id:
                values["user_id"] = remote_user_id

        # Task 7 Custom Field Mapping: Map all custom fields that have values on lead
        target_meta = client.fields_get("res.partner")
        rules = valid_mappings or self._get_sync_mapping_rules()
        for rule in rules:
            s_field = rule.get("source_field")
            t_field = rule.get("target_field")
            if s_field and t_field and (s_field.startswith("x_") or s_field == "BD"):
                if t_field in target_meta:
                    val = getattr(self, s_field, None)
                    if val is not None and val is not False and val != "":
                        values[t_field] = str(val) if not isinstance(val, (int, float, bool)) else val

        return values

    # -------------------------------------------------------------------------
    # Actions (Task 6 & Task 7)
    # -------------------------------------------------------------------------

    def action_sync_contact_odoo12(self):
        """Main action to synchronize contact from Odoo 1 to Odoo 2."""
        for lead in self:
            lead.write({
                "sync_status": "pending",
                "sync_message": "Đang kết nối và đồng bộ sang Odoo 2...",
            })

            try:
                # 0. Basic Validation
                composed_name = f"{lead.x_firstname or ''} {lead.x_lastname or ''}".strip()
                if not (lead.name or lead.contact_name or lead.partner_name or composed_name):
                    raise UserError(
                        _("Lead '%s' không có tên để tạo Contact. Vui lòng nhập Contact Name hoặc Lead Name.")
                        % lead.display_name
                    )

                # 1. Create or update local Contact on Odoo 1
                local_partner = lead._create_or_update_local_partner()
                lead.odoo1_partner_id = local_partner.id

                # 2. Get remote config and client
                config = lead._get_remote_config()
                client = lead._get_odoo2_client(config)

                # 3. Connect & Authenticate on Odoo 2
                client.authenticate()

                # 4. Validate Mapping & Auto-create missing custom fields on Odoo 2 (Task 7 Advanced)
                is_valid, valid_mappings, errors, missing = lead._validate_sync_mapping(
                    client, auto_create_missing=True
                )
                if not is_valid:
                    error_details = "\n".join(f"- {e}" for e in errors)
                    raise Odoo2ValidationError(
                        f"Xác thực mapping thất bại:\n{error_details}"
                    )

                # 5. Prepare data for Odoo 2
                remote_values = lead._prepare_remote_partner_values(client, valid_mappings=valid_mappings)
                _logger.info("[SYNC] Source record ID: %s", lead.id)
                _logger.info("[SYNC] Mapping payload: %s", {k: v for k, v in remote_values.items() if v})

                # 6. Duplicate Search & Create/Update on Odoo 2
                # Task 6 Priority: Phone/Mobile first, then Email
                phone = (lead.phone or lead.x_mobilephone or "").strip() or None
                email = (lead.email_from or lead.x_email_report or "").strip() or None

                remote_partner_id, action_taken = client.sync_partner(
                    remote_values,
                    email=email,
                    phone=phone,
                )

                _logger.info(
                    "[SYNC] Target record ID: %s (Action: %s)",
                    remote_partner_id,
                    action_taken,
                )
                _logger.info("[SYNC] Success")

                # 7. Update Sync Status on Odoo 1
                action_text = "Tạo mới" if action_taken == "created" else "Cập nhật"
                custom_count = len([k for k in remote_values if k.startswith("x_")])
                success_msg = (
                    f"Đồng bộ Contact Odoo1 → Odoo2 thành công. "
                    f"Remote Contact ID: {remote_partner_id} ({action_text}). "
                    f"Đã map {len(remote_values)} fields ({custom_count} custom fields)."
                )

                lead.write({
                    "odoo2_partner_id": remote_partner_id,
                    "sync_status": "success",
                    "sync_message": success_msg,
                    "sync_date": fields.Datetime.now(),
                })

            except (Odoo2ConnectionError, Odoo2AuthError, Odoo2ValidationError, Odoo2ClientError) as odoo2_err:
                _logger.error("[SYNC] Failed for Lead %s: %s", lead.id, odoo2_err)
                err_msg = str(odoo2_err)
                lead.write({
                    "sync_status": "failed",
                    "sync_message": f"Sync failed: {err_msg}",
                    "sync_date": fields.Datetime.now(),
                })
                raise UserError(_("Đồng bộ Contact thất bại:\n%s") % err_msg)

            except Exception as error:
                _logger.exception("Unexpected error syncing Lead %s", lead.id)
                err_msg = str(error)
                lead.write({
                    "sync_status": "failed",
                    "sync_message": f"Sync failed (Lỗi hệ thống): {err_msg}",
                    "sync_date": fields.Datetime.now(),
                })
                raise UserError(_("Đồng bộ Contact thất bại do lỗi không mong muốn:\n%s") % err_msg)

        return True

    def action_retry_sync_contact(self):
        """
        Retry contact synchronization (Task 6 Advanced Requirement).
        """
        return self.action_sync_contact_odoo12()

    @api.model
    def cron_retry_failed_contact_sync(self, limit=20):
        """
        Automated scheduled action to retry failed contact synchronizations.
        Task 6 Advanced Requirement: 'Thêm retry và sync status'.
        """
        failed_leads = self.search([("sync_status", "=", "failed")], limit=limit)
        _logger.info("[CRON-RETRY] Found %d failed leads to retry", len(failed_leads))
        retried_count = 0
        for lead in failed_leads:
            try:
                lead.action_sync_contact_odoo12()
                retried_count += 1
            except Exception as e:
                _logger.warning("[CRON-RETRY] Automated retry failed for Lead %s: %s", lead.id, e)
        return retried_count

