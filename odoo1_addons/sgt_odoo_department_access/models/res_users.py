# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError

# Danh sách XML IDs các nhóm quyền tối cao bất khả xâm phạm
PROTECTED_GROUP_XML_IDS = [
    "base.group_system",
    "base.group_erp_manager",
    "base.group_allow_export",
]


class ResUsers(models.Model):
    _inherit = "res.users"

    # 1. Thông tin mặc định của User (Default User Info)
    department_id = fields.Many2one(
        "hr.department",
        string="Phòng ban",
        help="Phòng ban trực thuộc của người dùng",
        index=True,
    )
    job_id = fields.Many2one(
        "hr.job",
        string="Chức vụ / Vị trí",
        help="Chức vụ hoặc vị trí công việc của người dùng trong công ty",
        index=True,
    )
    job_title = fields.Char(
        string="Chức danh công việc",
        help="Mô tả chức danh (VD: Chuyên viên Tuyển dụng, Nhân viên Kinh doanh)",
    )

    # 2. Phân quyền Chính sách (Policy) & Mẫu Chức vụ (Role Template)
    department_policy_id = fields.Many2one(
        "sgt.department.policy",
        string="Chính sách Phân quyền Phòng ban",
        help="Chính sách tập trung quy định các ứng dụng và nhóm quyền được phép truy cập",
        index=True,
    )
    role_template_id = fields.Many2one(
        "sgt.job.role.template",
        string="Mẫu phân quyền theo Chức vụ",
        help="Chọn mẫu phân quyền định sẵn cho chức vụ này để gán nhanh quyền truy cập",
    )

    # 3. Phân quyền Chức năng lớn & Tab nhỏ chi tiết (Features & Tabs)
    allowed_feature_ids = fields.Many2many(
        "sgt.app.feature",
        "sgt_user_feature_rel",
        "user_id",
        "feature_id",
        string="Chức năng được phép vào",
        help="Các ứng dụng / chức năng chính mà người dùng được phép truy cập",
    )
    allowed_tab_ids = fields.Many2many(
        "sgt.app.tab",
        "sgt_user_tab_rel",
        "user_id",
        "tab_id",
        string="Tab nhỏ được phép truy cập",
        help="Các tab nhỏ thuộc ứng dụng mà người dùng được phép truy cập",
    )

    allowed_feature_count = fields.Integer(string="Số Chức năng", compute="_compute_permission_counts")
    allowed_tab_count = fields.Integer(string="Số Tab nhỏ", compute="_compute_permission_counts")

    @api.depends("allowed_feature_ids", "allowed_tab_ids")
    def _compute_permission_counts(self):
        for user in self:
            user.allowed_feature_count = len(user.allowed_feature_ids)
            user.allowed_tab_count = len(user.allowed_tab_ids)

    @api.onchange("job_id", "department_id")
    def _onchange_job_id(self):
        """Khi chọn chức vụ hoặc phòng ban, tự động tìm mẫu phân quyền phù hợp nếu có"""
        if self.job_id:
            if not self.job_title:
                self.job_title = self.job_id.name
            domain = [("job_id", "=", self.job_id.id)]
            if self.department_id:
                domain.append(("department_id", "=", self.department_id.id))
            template = self.env["sgt.job.role.template"].search(domain, limit=1)
            if not template:
                template = self.env["sgt.job.role.template"].search([("job_id", "=", self.job_id.id)], limit=1)
            if template:
                self.role_template_id = template.id
                self._apply_role_template_values(template)

    @api.onchange("role_template_id")
    def _onchange_role_template_id(self):
        """Khi chọn mẫu chức vụ, nạp các quyền tương ứng"""
        if self.role_template_id:
            self._apply_role_template_values(self.role_template_id)

    @api.onchange("allowed_feature_ids")
    def _onchange_allowed_feature_ids(self):
        """
        Khi thay đổi các module ở Phân quyền Chức năng (Modules / Apps):
        1. Tự động loại bỏ các Tab nhỏ của những Chức năng không còn được chọn.
        2. Tự động bổ sung các Tab nhỏ thuộc các Chức năng mới được chọn thêm.
        3. Cập nhật domain động cho danh sách tab.
        """
        if not self.allowed_feature_ids:
            self.allowed_tab_ids = [(5, 0, 0)]
            return {
                "domain": {
                    "allowed_tab_ids": [("id", "=", 0)],
                }
            }

        selected_features = self.allowed_feature_ids

        # 1. Giữ lại những tab hiện tại vẫn thuộc các chức năng đang chọn
        retained_tabs = self.allowed_tab_ids.filtered(lambda t: t.feature_id in selected_features)

        # 2. Tìm xem những chức năng nào mới chọn thêm mà chưa có tab nào trong danh sách
        retained_features = retained_tabs.mapped("feature_id")
        new_features = selected_features - retained_features

        # 3. Lấy toàn bộ Tab nhỏ của các chức năng mới thêm vào
        new_tabs = self.env["sgt.app.tab"].search([("feature_id", "in", new_features.ids)])

        self.allowed_tab_ids = retained_tabs | new_tabs
        return {
            "domain": {
                "allowed_tab_ids": [("feature_id", "in", selected_features.ids)],
            }
        }

    def _apply_role_template_values(self, template):
        if template.department_id and not self.department_id:
            self.department_id = template.department_id
        if template.job_id and not self.job_id:
            self.job_id = template.job_id
        self.allowed_feature_ids = template.allowed_feature_ids
        self.allowed_tab_ids = template.allowed_tab_ids

    def action_apply_role_template(self):
        """Áp dụng nhanh các chức năng và tab từ Mẫu chức vụ"""
        self.ensure_one()
        if not self.role_template_id:
            raise UserError(_("Vui lòng chọn Mẫu phân quyền theo Chức vụ trước khi bấm Áp dụng."))
        self.write({
            "allowed_feature_ids": [(6, 0, self.role_template_id.allowed_feature_ids.ids)],
            "allowed_tab_ids": [(6, 0, self.role_template_id.allowed_tab_ids.ids)],
            "department_id": self.role_template_id.department_id.id if self.role_template_id.department_id else self.department_id.id,
            "job_id": self.role_template_id.job_id.id if self.role_template_id.job_id else self.job_id.id,
        })
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Áp dụng thành công"),
                "message": _("Đã gán %s chức năng và %s tab cho người dùng theo mẫu '%s'.") % (
                    len(self.allowed_feature_ids),
                    len(self.allowed_tab_ids),
                    self.role_template_id.name,
                ),
                "type": "success",
                "sticky": False,
            },
        }

    def action_select_all_tabs_for_allowed_features(self):
        """Tự động chọn tất cả các tab thuộc các chức năng đã cấp phép"""
        self.ensure_one()
        if not self.allowed_feature_ids:
            raise UserError(_("Vui lòng chọn ít nhất một Chức năng trước khi chọn tab."))
        all_tabs = self.env["sgt.app.tab"].search([("feature_id", "in", self.allowed_feature_ids.ids)])
        self.write({
            "allowed_tab_ids": [(6, 0, all_tabs.ids)],
        })
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Đã chọn toàn bộ Tab"),
                "message": _("Đã tự động chọn %s tab thuộc %s chức năng được cấp.") % (
                    len(all_tabs),
                    len(self.allowed_feature_ids),
                ),
                "type": "success",
                "sticky": False,
            },
        }

    def action_clear_all_tabs(self):
        """Xóa chọn toàn bộ tab để chọn lại"""
        self.ensure_one()
        self.write({"allowed_tab_ids": [(5, 0, 0)]})

    def action_apply_department_policy(self):
        """Kích hoạt áp dụng chính sách phân quyền cho người dùng từ giao diện."""
        self.ensure_one()
        if not self.department_policy_id:
            raise UserError("Vui lòng chọn Chính sách Phân quyền Phòng ban trước khi áp dụng.")

        # BẢO VỆ ADMIN: Tuyệt đối không cho phép áp dụng hạn chế lên tài khoản Admin
        if self._is_protected_admin():
            self.env["sgt.department.access.log"].create({
                "operator_id": self.env.uid,
                "user_id": self.id,
                "user_login": self.login,
                "policy_id": self.department_policy_id.id,
                "policy_name": self.department_policy_id.name,
                "action_type": "skip_admin",
                "status": "warning",
                "note": "Hệ thống bảo vệ đã tự động từ chối thay đổi quyền trên tài khoản Administrator tối cao.",
            })
            raise UserError(
                "BẢO VỆ HỆ THỐNG: Tài khoản Quản trị viên tối cao (Admin) được giữ nguyên toàn bộ quyền hiện tại. "
                "Không được phép áp dụng chính sách phân quyền phòng ban hạn chế lên tài khoản này."
            )

        res = self._apply_policy_permissions(self.department_policy_id)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Áp dụng Chính sách Thành công",
                "message": f"Đã cập nhật phân quyền cho '{self.name}' theo chính sách: {self.department_policy_id.name}",
                "type": "success",
                "sticky": False,
            },
        }

    def _is_protected_admin(self):
        """Kiểm tra xem người dùng có phải là tài khoản Admin được bảo vệ hay không."""
        self.ensure_one()
        if self.id in (1, 2) or (self.login and self.login.lower() == "admin"):
            return True
        admin_group = self.env.ref("base.group_system", raise_if_not_found=False)
        if admin_group and admin_group.id in self.group_ids.ids:
            return True
        return False

    def _apply_policy_permissions(self, policy):
        """Thực hiện cấp và thu hồi nhóm quyền có kiểm soát cho người dùng."""
        self.ensure_one()
        if self._is_protected_admin():
            return False

        protected_group_ids = set()
        for xml_id in PROTECTED_GROUP_XML_IDS:
            grp = self.env.ref(xml_id, raise_if_not_found=False)
            if grp:
                protected_group_ids.add(grp.id)

        # 1. Nhóm cần cấp (Grant)
        grant_ids = set(policy.grant_group_ids.ids)
        internal_user_group = self.env.ref("base.group_user", raise_if_not_found=False)
        if internal_user_group:
            grant_ids.add(internal_user_group.id)

        # 2. Nhóm cần thu hồi (Revoke) - loại trừ các nhóm bảo vệ
        revoke_ids = set(policy.revoke_group_ids.ids) - protected_group_ids

        # Tránh thu hồi nhóm nằm trong danh sách cấp
        revoke_ids = revoke_ids - grant_ids

        current_gids = set(self.group_ids.ids)
        to_add = grant_ids - current_gids
        to_remove = revoke_ids.intersection(current_gids)

        commands = []
        for gid in to_add:
            commands.append((4, gid))
        for gid in to_remove:
            commands.append((3, gid))

        update_vals = {}
        if commands:
            update_vals["group_ids"] = commands

        if policy.department_id and self.department_id != policy.department_id:
            update_vals["department_id"] = policy.department_id.id

        # Đồng bộ tự động sang allowed_feature_ids & allowed_tab_ids
        feature_codes = []
        if policy.code in ("POL_SALES_STAFF", "POL_SALES_MANAGER"):
            feature_codes.extend(["CRM", "SOCIAL_CRM", "CONTACTS", "CALENDAR", "DISCUSS"])
        elif policy.code in ("POL_HR_STAFF", "POL_HR_MANAGER"):
            feature_codes.extend(["HRM", "EMPLOYEES", "CONTACTS", "CALENDAR", "DISCUSS"])

        if feature_codes:
            features = self.env["sgt.app.feature"].search([("code", "in", feature_codes)])
            if features:
                update_vals["allowed_feature_ids"] = [(6, 0, features.ids)]
                all_tabs = self.env["sgt.app.tab"].search([("feature_id", "in", features.ids)])
                if all_tabs:
                    update_vals["allowed_tab_ids"] = [(6, 0, all_tabs.ids)]

        if update_vals:
            self.with_context(skip_policy_apply=True).write(update_vals)

        # Ghi nhật ký kiểm toán (Audit Log)
        added_names = [self.env["res.groups"].browse(g).name for g in to_add]
        removed_names = [self.env["res.groups"].browse(g).name for g in to_remove]

        self.env["sgt.department.access.log"].create({
            "operator_id": self.env.uid,
            "user_id": self.id,
            "user_login": self.login,
            "policy_id": policy.id,
            "policy_name": policy.name,
            "action_type": "apply",
            "status": "success",
            "granted_groups_info": ", ".join(str(n) for n in added_names) if added_names else "Không có nhóm mới",
            "revoked_groups_info": ", ".join(str(n) for n in removed_names) if removed_names else "Không có nhóm bị thu hồi",
            "note": f"Đã áp dụng chính sách '{policy.name}'. Cấp {len(to_add)} nhóm, thu hồi {len(to_remove)} nhóm.",
        })
        return True

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        for user in users:
            if user.department_policy_id and not user._is_protected_admin():
                user._apply_policy_permissions(user.department_policy_id)
        return users

    def write(self, vals):
        res = super().write(vals)
        if "department_policy_id" in vals and not self.env.context.get("skip_policy_apply"):
            for user in self:
                if user.department_policy_id and not user._is_protected_admin():
                    user._apply_policy_permissions(user.department_policy_id)

        if "allowed_feature_ids" in vals and "allowed_tab_ids" not in vals:
            for user in self:
                invalid_tabs = user.allowed_tab_ids.filtered(lambda t: t.feature_id not in user.allowed_feature_ids)
                if invalid_tabs:
                    user.write({"allowed_tab_ids": [(3, t.id) for t in invalid_tabs]})

        if any(k in vals for k in ("allowed_feature_ids", "allowed_tab_ids", "department_policy_id", "role_template_id")):
            self.env.registry.clear_cache()
        return res
