import logging
import xmlrpc.client

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class CrmLead(models.Model):
    _inherit = "crm.lead"

    x_deal_id = fields.Char(
        string="Deal Code (NL)",
        index=True,
        copy=False,
    )

    sync_log_ids = fields.One2many(
        "sgt.odoo.deal.sync.log",
        "lead_id",
        string="Deal Sync Logs",
    )

    x_odoo1_deal_id = fields.Integer(
        string="Odoo1 Deal ID",
        index=True,
        copy=False,
    )

    odoo2_lead_id = fields.Integer(
        string="Odoo2 Deal ID",
        readonly=True,
        copy=False,
    )

    odoo2_sync_status = fields.Selection(
        [
            ("not_synced", "Not Synced"),
            ("pending", "Pending"),
            ("success", "Success"),
            ("error", "Error"),
        ],
        string="Odoo2 Sync Status",
        default="not_synced",
        readonly=True,
        copy=False,
    )

    odoo2_sync_error = fields.Text(
        string="Odoo2 Sync Error",
        readonly=True,
        copy=False,
    )

    odoo2_last_sync = fields.Datetime(
        string="Last Sync",
        readonly=True,
        copy=False,
    )

    odoo2_sync_count = fields.Integer(
        string="Sync Count",
        readonly=True,
        copy=False,
        default=0,
    )

    def init(self):
        super().init()
        self.env.cr.execute("""
            UPDATE crm_lead
            SET x_deal_id = 'NL' || id
            WHERE x_deal_id IS NULL OR x_deal_id = '';
        """)

    def _get_odoo2_config(self):
        params = self.env["ir.config_parameter"].sudo()

        return {
            "url": (
                params.get_param("sgt_odoo_deal_sync.odoo2_url")
                or "http://host.docker.internal:8071"
            ).rstrip("/"),
            "db": (
                params.get_param("sgt_odoo_deal_sync.odoo2_db")
                or "sgt_odoo_02"
            ),
            "username": params.get_param("sgt_odoo_deal_sync.odoo2_username") or "",
            "password": params.get_param("sgt_odoo_deal_sync.odoo2_password") or "",
            "auto_sync": (
                params.get_param("sgt_odoo_deal_sync.auto_sync", "True") == "True"
            ),
            "retry_enabled": (
                params.get_param("sgt_odoo_deal_sync.retry_enabled", "True") == "True"
            ),
        }

    def _connect_odoo2(self):
        config = self._get_odoo2_config()

        if not config["username"]:
            raise ValueError("Chưa cấu hình Odoo2 Username trong Settings.")

        if not config["password"]:
            raise ValueError("Chưa cấu hình Odoo2 Password trong Settings.")

        common = xmlrpc.client.ServerProxy(
            f"{config['url']}/xmlrpc/2/common",
            allow_none=True,
        )

        uid = common.authenticate(
            config["db"],
            config["username"],
            config["password"],
            {},
        )

        if not uid:
            raise ValueError("Xác thực Odoo2 XML-RPC thất bại (sai Username, Password hoặc Database).")

        models_proxy = xmlrpc.client.ServerProxy(
            f"{config['url']}/xmlrpc/2/object",
            allow_none=True,
        )

        return config, uid, models_proxy

    def _prepare_remote_values(self):
        self.ensure_one()

        values = {
            "name": str(self.name) if self.name else "Untitled Deal",
            "type": str(self.type) if self.type else "opportunity",
            "priority": str(self.priority) if self.priority else "0",
            "description": str(self.description) if self.description else False,
            "expected_revenue": float(self.expected_revenue or 0.0),
            "probability": float(self.probability or 0.0),
            "date_deadline": (
                self.date_deadline.strftime("%Y-%m-%d")
                if self.date_deadline
                else False
            ),
            "contact_name": str(self.contact_name) if self.contact_name else False,
            "partner_name": str(self.partner_name or (self.partner_id.name if self.partner_id else "")) or False,
            "email_from": str(self.email_from) if self.email_from else False,
            "phone": str(self.phone) if self.phone else False,
            "street": str(self.street) if self.street else False,
            "street2": str(self.street2) if self.street2 else False,
            "city": str(self.city) if self.city else False,
            "zip": str(self.zip) if self.zip else False,
            "x_sgt_source_odoo": "odoo1",
            "x_sgt_source_lead_id": self.id,
            "x_odoo1_deal_id": self.id,
            "x_deal_id": f"NL{self.id}",
        }

        return values

    def _find_remote_deal(self, models_proxy, config, uid):
        self.ensure_one()

        # 1. Search by x_deal_id (format: NL{ODOO1_LEAD_ID})
        try:
            result = models_proxy.execute_kw(
                config["db"],
                uid,
                config["password"],
                "crm.lead",
                "search",
                [[["x_deal_id", "=", f"NL{self.id}"]]],
                {"limit": 1},
            )
            if result:
                return result[0]
        except Exception:
            pass

        # 2. Search by x_sgt_source_odoo & x_sgt_source_lead_id
        domain = [
            ["x_sgt_source_odoo", "=", "odoo1"],
            ["x_sgt_source_lead_id", "=", self.id],
        ]

        try:
            result = models_proxy.execute_kw(
                config["db"],
                uid,
                config["password"],
                "crm.lead",
                "search",
                [domain],
                {"limit": 1},
            )

            if result:
                return result[0]

            # 3. Fallback search by x_odoo1_deal_id
            result = models_proxy.execute_kw(
                config["db"],
                uid,
                config["password"],
                "crm.lead",
                "search",
                [[["x_odoo1_deal_id", "=", self.id]]],
                {"limit": 1},
            )

            if result:
                return result[0]

        except Exception:
            _logger.exception(
                "Cannot search Odoo2 deal."
            )

        return False

    def _sync_one_to_odoo2(self, operation="create"):
        self.ensure_one()

        config, uid, models_proxy = self._connect_odoo2()

        values = self._prepare_remote_values()

        remote_id = self.odoo2_lead_id

        if not remote_id:
            remote_id = self._find_remote_deal(
                models_proxy,
                config,
                uid,
            )

        if remote_id:
            models_proxy.execute_kw(
                config["db"],
                uid,
                config["password"],
                "crm.lead",
                "write",
                [[remote_id], values],
            )
            operation = "update"
        else:
            remote_id = models_proxy.execute_kw(
                config["db"],
                uid,
                config["password"],
                "crm.lead",
                "create",
                [values],
            )
            operation = "create"

        return remote_id, operation

    def _mark_sync_success(self, remote_id):
        self.ensure_one()

        self.write({
            "odoo2_lead_id": remote_id,
            "odoo2_sync_status": "success",
            "odoo2_sync_error": False,
            "odoo2_last_sync": fields.Datetime.now(),
            "odoo2_sync_count": self.odoo2_sync_count + 1,
        })

    def _mark_sync_error(self, error):
        self.ensure_one()

        self.write({
            "odoo2_sync_status": "error",
            "odoo2_sync_error": str(error),
            "odoo2_last_sync": fields.Datetime.now(),
            "odoo2_sync_count": self.odoo2_sync_count + 1,
        })

    def action_sync_to_odoo2(self):
        for lead in self.with_context(syncing_odoo2=True):
            is_update = bool(lead.odoo2_lead_id)
            sync_success = False
            remote_id = False
            operation = "create"
            error_message = False

            # Phase 1: Call Odoo 2 via XML-RPC outside local DB writes
            try:
                remote_id, operation = lead._sync_one_to_odoo2()
                sync_success = True
            except Exception as error:
                _logger.exception("Odoo2 Deal synchronization failed.")
                sync_success = False
                error_message = str(error)

            # Phase 2: Record sync status and sync log in Odoo 1 with savepoint
            try:
                with self.env.cr.savepoint():
                    if sync_success:
                        lead._mark_sync_success(remote_id)
                        self.env["sgt.odoo.deal.sync.log"].create({
                            "lead_id": lead.id,
                            "lead_name": lead.name,
                            "operation": operation,
                            "status": "success",
                            "remote_id": remote_id,
                            "message": (
                                f"Deal synchronized successfully ({operation.upper()}). "
                                f"Odoo1 Lead #{lead.id} -> Odoo2 Deal #{remote_id}"
                            ),
                        })
                    else:
                        lead._mark_sync_error(error_message)
                        self.env["sgt.odoo.deal.sync.log"].create({
                            "lead_id": lead.id,
                            "lead_name": lead.name,
                            "operation": "update" if is_update else "create",
                            "status": "error",
                            "remote_id": lead.odoo2_lead_id or False,
                            "message": error_message,
                        })
            except Exception:
                _logger.exception("Failed to write deal sync status/log into database.")

        if len(self) == 1:
            lead = self[0]
            if lead.odoo2_sync_status == "success":
                return {
                    "type": "ir.actions.client",
                    "tag": "display_notification",
                    "params": {
                        "title": "Đồng bộ thành công",
                        "message": f"Deal đã đồng bộ sang Odoo2 thành công! Remote ID: {lead.odoo2_lead_id}",
                        "type": "success",
                        "sticky": False,
                    },
                }
            else:
                return {
                    "type": "ir.actions.client",
                    "tag": "display_notification",
                    "params": {
                        "title": "Đồng bộ thất bại",
                        "message": f"Lỗi đồng bộ: {lead.odoo2_sync_error}",
                        "type": "danger",
                        "sticky": True,
                    },
                }

        return True

    def action_retry_sync(self):
        return self.action_sync_to_odoo2()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)

        for record in records:
            if not record.x_deal_id and record.id:
                record.x_deal_id = f"NL{record.id}"

        if not self.env.context.get("install_mode") and not self.env.context.get("syncing_odoo2"):
            config = self.env["crm.lead"]._get_odoo2_config()
            if config["auto_sync"] and config.get("username") and config.get("password"):
                for record in records:
                    try:
                        record.action_sync_to_odoo2()
                    except Exception:
                        _logger.exception(
                            "Automatic Deal synchronization failed."
                        )

        return records

    def write(self, vals):
        result = super().write(vals)

        if self.env.context.get("install_mode") or self.env.context.get("syncing_odoo2"):
            return result

        important_fields = {
            "name",
            "description",
            "expected_revenue",
            "probability",
            "date_deadline",
            "contact_name",
            "email_from",
            "phone",
            "partner_id",
            "stage_id",
            "priority",
            "type",
        }

        should_sync = bool(important_fields.intersection(vals.keys()))

        if should_sync:
            config = self.env["crm.lead"]._get_odoo2_config()
            if config["auto_sync"] and config.get("username") and config.get("password"):
                for record in self:
                    try:
                        record.action_sync_to_odoo2()
                    except Exception:
                        _logger.exception(
                            "Automatic Deal update synchronization failed."
                        )

        return result

    @api.model
    def cron_retry_failed_sync(self):
        config = self.env["crm.lead"]._get_odoo2_config()

        if not config["retry_enabled"] or not config.get("username") or not config.get("password"):
            return True

        failed_records = self.search(
            [
                ("odoo2_sync_status", "=", "error"),
                ("odoo2_sync_count", "<", 3),
            ],
            limit=50,
            order="odoo2_last_sync asc",
        )

        for record in failed_records:
            try:
                record.action_sync_to_odoo2()
            except Exception:
                _logger.exception(
                    "Cron retry failed for Deal %s",
                    record.id,
                )

        return True

    @api.model
    def cron_sync_pending(self):
        config = self.env["crm.lead"]._get_odoo2_config()

        if not config.get("auto_sync") or not config.get("username") or not config.get("password"):
            return True

        pending_records = self.search(
            [
                (
                    "odoo2_sync_status",
                    "in",
                    ["pending", "not_synced"],
                ),
                ("odoo2_sync_count", "<", 3),
            ],
            limit=50,
            order="create_date asc",
        )

        for record in pending_records:
            try:
                record.action_sync_to_odoo2()
            except Exception:
                _logger.exception(
                    "Cron pending synchronization failed."
                )

        return True

    def action_batch_sync_to_odoo2(self):
        records = self

        for record in records:
            try:
                record.action_sync_to_odoo2()
            except Exception:
                _logger.exception("Batch synchronization failed.")

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Batch synchronization completed",
                "message": f"{len(records)} Deal(s) processed.",
                "type": "success",
                "sticky": False,
            },
        }