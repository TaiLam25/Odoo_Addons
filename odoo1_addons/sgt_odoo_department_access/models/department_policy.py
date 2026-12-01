# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError, UserError


class SgtDepartmentPolicy(models.Model):
    _name = "sgt.department.policy"
    _description = "Chính sách Phân quyền Phòng ban"
    _order = "department_type, role_type, name"

    name = fields.Char(
        string="Tên chính sách",
        required=True,
        index=True,
    )
    code = fields.Char(
        string="Mã chính sách",
        required=True,
        index=True,
    )
    department_id = fields.Many2one(
        "hr.department",
        string="Phòng ban áp dụng",
        index=True,
    )
    department_type = fields.Selection(
        [
            ("hr", "Phòng Nhân sự (HR)"),
            ("sales", "Phòng Kinh doanh (Sales)"),
            ("other", "Phòng ban khác"),
        ],
        string="Loại phòng ban",
        required=True,
        default="hr",
        index=True,
    )
    role_type = fields.Selection(
        [
            ("staff", "Nhân viên (Staff)"),
            ("manager", "Trưởng phòng (Manager)"),
        ],
        string="Cấp bậc vai trò",
        required=True,
        default="staff",
        index=True,
    )
    description = fields.Text(
        string="Mô tả phạm vi quyền",
    )
    active = fields.Boolean(
        string="Đang kích hoạt",
        default=True,
    )
    grant_group_ids = fields.Many2many(
        "res.groups",
        "sgt_dept_policy_grant_rel",
        "policy_id",
        "group_id",
        string="Nhóm quyền được CẤP (Grant Groups)",
        help="Các nhóm quyền sẽ được tự động trao cho người dùng khi áp dụng chính sách này.",
    )
    revoke_group_ids = fields.Many2many(
        "res.groups",
        "sgt_dept_policy_revoke_rel",
        "policy_id",
        "group_id",
        string="Nhóm quyền bị THU HỒI (Revoke Groups)",
        help="Các nhóm quyền sẽ bị chủ động loại bỏ khỏi người dùng khi áp dụng chính sách này.",
    )
    user_ids = fields.One2many(
        "res.users",
        "department_policy_id",
        string="Người dùng đang áp dụng",
    )
    user_count = fields.Integer(
        string="Số lượng người dùng",
        compute="_compute_user_count",
    )

    @api.constrains("code")
    def _check_code_unique(self):
        for rec in self:
            if rec.code:
                dup = self.search([("code", "=", rec.code), ("id", "!=", rec.id)], limit=1)
                if dup:
                    raise ValidationError(f"Mã chính sách '{rec.code}' đã tồn tại!")

    def _compute_user_count(self):
        for rec in self:
            rec.user_count = len(rec.user_ids)

    def action_apply_to_policy_users(self):
        """Áp dụng chính sách hàng loạt cho toàn bộ người dùng đang gán chính sách này."""
        self.ensure_one()
        target_users = self.user_ids.filtered(lambda u: u.active)
        if not target_users:
            raise UserError(f"Chính sách '{self.name}' hiện chưa được gán cho người dùng nào đang hoạt động.")

        success_count = 0
        skipped_count = 0
        for user in target_users:
            # Bảo vệ an toàn: Bỏ qua Admin
            if user.id in (1, 2) or user.login == "admin" or user.has_group("base.group_system"):
                skipped_count += 1
                continue
            user._apply_policy_permissions(self)
            success_count += 1

        msg = f"Đã cập nhật quyền thành công cho {success_count} người dùng theo chính sách '{self.name}'."
        if skipped_count:
            msg += f" (Đã tự động bỏ qua {skipped_count} tài khoản Quản trị viên tối cao để bảo vệ hệ thống)."

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Áp dụng Chính sách Hoàn tất",
                "message": msg,
                "type": "success",
                "sticky": False,
            },
        }

    def action_view_policy_users(self):
        """Mở danh sách người dùng đang áp dụng chính sách này."""
        self.ensure_one()
        return {
            "name": f"Người dùng - {self.name}",
            "type": "ir.actions.act_window",
            "res_model": "res.users",
            "view_mode": "list,form",
            "domain": [("department_policy_id", "=", self.id)],
            "context": {"default_department_policy_id": self.id},
        }
