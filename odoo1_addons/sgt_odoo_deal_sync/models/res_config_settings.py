import xmlrpc.client

from odoo import fields, models
from odoo.exceptions import UserError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    sgt_odoo2_url = fields.Char(
        string="Odoo2 URL",
        config_parameter="sgt_odoo_deal_sync.odoo2_url",
        default="http://host.docker.internal:8071",
    )

    sgt_odoo2_db = fields.Char(
        string="Odoo2 Database",
        config_parameter="sgt_odoo_deal_sync.odoo2_db",
        default="sgt_odoo_02",
    )

    sgt_odoo2_username = fields.Char(
        string="Odoo2 Username",
        config_parameter="sgt_odoo_deal_sync.odoo2_username",
    )

    sgt_odoo2_password = fields.Char(
        string="Odoo2 Password",
        config_parameter="sgt_odoo_deal_sync.odoo2_password",
    )

    sgt_auto_sync = fields.Boolean(
        string="Automatic Synchronization",
        config_parameter="sgt_odoo_deal_sync.auto_sync",
        default=True,
    )

    sgt_retry_enabled = fields.Boolean(
        string="Automatic Retry",
        config_parameter="sgt_odoo_deal_sync.retry_enabled",
        default=True,
    )

    def action_test_odoo2_connection(self):
        self.ensure_one()

        url = (self.sgt_odoo2_url or "").strip().rstrip("/")
        db = (self.sgt_odoo2_db or "").strip()
        username = (self.sgt_odoo2_username or "").strip()
        password = self.sgt_odoo2_password or ""

        if not url:
            raise UserError("Vui lòng nhập Odoo2 URL.")

        if not db:
            raise UserError("Vui lòng nhập Odoo2 Database.")

        if not username:
            raise UserError("Vui lòng nhập Odoo2 Username.")

        if not password:
            raise UserError("Vui lòng nhập Odoo2 Password.")

        try:
            common = xmlrpc.client.ServerProxy(
                f"{url}/xmlrpc/2/common",
                allow_none=True,
            )

            uid = common.authenticate(
                db,
                username,
                password,
                {},
            )

            if not uid:
                raise UserError(
                    "Kết nối tới Odoo2 được nhưng xác thực thất bại (sai Database, Username hoặc Password)."
                )

            self.env["sgt.odoo.deal.sync.log"].create({
                "operation": "test",
                "status": "success",
                "message": (
                    f"Kết nối Odoo2 thành công. "
                    f"URL={url}, DB={db}, UID={uid}"
                ),
            })

            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": "Kết nối thành công",
                    "message": f"Kết nối Odoo2 thành công! UID: {uid}",
                    "type": "success",
                    "sticky": False,
                },
            }

        except UserError:
            raise

        except Exception as error:
            self.env["sgt.odoo.deal.sync.log"].create({
                "operation": "test",
                "status": "error",
                "message": str(error),
            })

            raise UserError(
                f"Không thể kết nối tới Odoo2:\n{error}"
            )