# -*- coding: utf-8 -*-
from odoo import fields, models


class SgtDepartmentAccessLog(models.Model):
    _name = "sgt.department.access.log"
    _description = "Nhật ký Kiểm toán Phân quyền Phòng ban"
    _order = "create_date desc"

    operator_id = fields.Many2one(
        "res.users",
        string="Người thực hiện",
        default=lambda self: self.env.user,
        readonly=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Người dùng bị tác động",
        readonly=True,
        index=True,
    )
    user_login = fields.Char(
        string="Tài khoản (Login)",
        readonly=True,
        index=True,
    )
    policy_id = fields.Many2one(
        "sgt.department.policy",
        string="Chính sách",
        readonly=True,
    )
    policy_name = fields.Char(
        string="Tên chính sách",
        readonly=True,
    )
    action_type = fields.Selection(
        [
            ("apply", "Áp dụng chính sách"),
            ("revoke", "Gỡ bỏ chính sách"),
            ("skip_admin", "Bảo vệ Admin (Tự động bỏ qua)"),
        ],
        string="Loại hành động",
        required=True,
        readonly=True,
    )
    status = fields.Selection(
        [
            ("success", "Thành công"),
            ("warning", "Cảnh báo"),
            ("error", "Lỗi"),
        ],
        string="Trạng thái",
        required=True,
        readonly=True,
        index=True,
    )
    granted_groups_info = fields.Text(
        string="Nhóm quyền đã cấp",
        readonly=True,
    )
    revoked_groups_info = fields.Text(
        string="Nhóm quyền đã thu hồi",
        readonly=True,
    )
    note = fields.Text(
        string="Ghi chú chi tiết",
        readonly=True,
    )
    create_date = fields.Datetime(
        string="Thời điểm ghi nhận",
        readonly=True,
    )
