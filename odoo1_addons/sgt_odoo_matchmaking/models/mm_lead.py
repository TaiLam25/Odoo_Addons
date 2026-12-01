import re
from odoo import api, fields, models
from odoo.exceptions import ValidationError



class MmLead(models.Model):
    _name = "mm.lead"
    _description = "Hồ sơ Match Making"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    # ============================================================
    # A. THÔNG TIN HỒ SƠ
    # ============================================================

    name = fields.Char(
        string="Mã hồ sơ",
        required=True,
        copy=False,
        default="New",
        readonly=True,
        index=True,
        help="Định dạng tự động: MM{id} Company A Company B XSGT",
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Bên A (Contact A)",
        required=True,
        tracking=True,
        index=True,
        help="Chọn đối tác hoặc doanh nghiệp Bên A",
    )
    partner_id_2 = fields.Many2one(
        comodel_name="res.partner",
        string="Bên B (Contact B)",
        required=True,
        tracking=True,
        index=True,
        help="Chọn đối tác hoặc doanh nghiệp Bên B",
    )
    stage_id = fields.Many2one(
        comodel_name="mm.stage",
        string="Giai đoạn",
        required=True,
        tracking=True,
        default=lambda self: self._default_stage_id(),
        group_expand="_read_group_stage_ids",
        copy=False,
        index=True,
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Người phụ trách",
        default=lambda self: self.env.user,
        tracking=True,
        index=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Công ty",
        default=lambda self: self.env.company,
    )
    active = fields.Boolean(
        string="Đang hoạt động",
        default=True,
    )
    notes = fields.Html(
        string="Ghi chú kết nối",
        help="Ghi chú chi tiết về nhu cầu hợp tác và kết quả trao đổi.",
    )

    # ============================================================
    # B. THÔNG TIN LIÊN HỆ BÊN A
    # ============================================================

    email_1 = fields.Char(
        string="Email Bên A",
        tracking=True,
        help="Email liên hệ của Bên A (mặc định lấy từ Contact A, có thể chỉnh sửa)",
    )
    phone_1 = fields.Char(
        string="Điện thoại Bên A",
        tracking=True,
        help="Số điện thoại của Bên A (mặc định lấy từ Contact A, có thể chỉnh sửa)",
    )

    # ============================================================
    # C. THÔNG TIN LIÊN HỆ BÊN B
    # ============================================================

    email_2 = fields.Char(
        string="Email Bên B",
        tracking=True,
        help="Email liên hệ của Bên B (mặc định lấy từ Contact B, có thể chỉnh sửa)",
    )
    phone_2 = fields.Char(
        string="Điện thoại Bên B",
        tracking=True,
        help="Số điện thoại của Bên B (mặc định lấy từ Contact B, có thể chỉnh sửa)",
    )

    # ============================================================
    # D. KIỂM TRA TRÙNG LẶP & CHỐNG TẠO SAI
    # ============================================================

    duplicate_lead_id = fields.Many2one(
        comodel_name="mm.lead",
        string="Hồ sơ trùng lặp",
        compute="_compute_duplicate_lead_id",
        help="Hồ sơ Match Making đã tồn tại giữa hai đối tác này (phát hiện cả A–B và B–A).",
    )
    has_duplicate = fields.Boolean(
        string="Đã có hồ sơ trùng",
        compute="_compute_duplicate_lead_id",
        help="Đánh dấu True nếu cặp đối tác này đã có hồ sơ Match Making trong hệ thống.",
    )
    allow_duplicate = fields.Boolean(
        string="Cho phép tạo trùng (ngoại lệ)",
        default=False,
        copy=False,
        help="Đánh dấu nếu cố ý tạo thêm hồ sơ Match Making mới cho cặp đối tác này.",
    )

    def _find_duplicate_lead(self):
        """
        Tìm hồ sơ Match Making đã tồn tại giữa 2 đối tác.
        Phát hiện cả 2 chiều:
        - Chiều thuận: partner_id = A AND partner_id_2 = B
        - Chiều ngược: partner_id = B AND partner_id_2 = A
        Loại trừ chính bản ghi hiện tại (self.id).
        """
        self.ensure_one()
        if not self.partner_id or not self.partner_id_2:
            return self.env["mm.lead"].browse()

        p1_id = self.partner_id.id
        p2_id = self.partner_id_2.id

        current_id = self.id or (self._origin.id if hasattr(self, "_origin") else 0) or 0

        domain = [
            ("id", "!=", current_id),
            "|",
            "&", ("partner_id", "=", p1_id), ("partner_id_2", "=", p2_id),
            "&", ("partner_id", "=", p2_id), ("partner_id_2", "=", p1_id),
        ]
        return self.search(domain, limit=1)

    @api.depends("partner_id", "partner_id_2")
    def _compute_duplicate_lead_id(self):
        """Tính toán hồ sơ trùng lặp cho từng bản ghi."""
        for lead in self:
            dup = lead._find_duplicate_lead()
            lead.duplicate_lead_id = dup.id if dup else False
            lead.has_duplicate = bool(dup)

    def action_open_duplicate_lead(self):
        """Hành động mở xem hồ sơ Match Making đã tồn tại thay vì tạo mới."""
        self.ensure_one()
        dup = self.duplicate_lead_id or self._find_duplicate_lead()
        if not dup:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": "Thông báo",
                    "message": "Không tìm thấy hồ sơ Match Making trùng lặp.",
                    "type": "info",
                    "sticky": False,
                },
            }
        return {
            "name": f"Hồ sơ Match Making: {dup.name}",
            "type": "ir.actions.act_window",
            "res_model": "mm.lead",
            "res_id": dup.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }

    # ============================================================
    # CONSTRAINTS & VALIDATIONS
    # ============================================================

    @api.constrains("partner_id", "partner_id_2", "stage_id", "allow_duplicate")
    def _check_partner_constraints(self):
        """
        Kiểm tra chặt chẽ phía server:
        1. Bắt buộc các trường cốt lõi: partner_id, partner_id_2, stage_id.
        2. Không cho phép Contact A và Contact B là cùng một Contact.
        3. Chống tạo trùng lặp nếu cặp Contact đã có hồ sơ Match Making (cả chiều A-B và B-A).
        """
        for lead in self:
            # 1. Bắt buộc dữ liệu phía server
            if not lead.partner_id:
                raise ValidationError("Bên A (Contact A) là trường thông tin bắt buộc!")
            if not lead.partner_id_2:
                raise ValidationError("Bên B (Contact B) là trường thông tin bắt buộc!")
            if not lead.stage_id:
                raise ValidationError("Giai đoạn Match Making (Stage) là trường thông tin bắt buộc!")

            # 2. Ràng buộc không được chọn cùng một đối tác
            if lead.partner_id and lead.partner_id_2 and lead.partner_id.id == lead.partner_id_2.id:
                raise ValidationError(
                    "Contact A và Contact B không thể là cùng một đối tác/doanh nghiệp! "
                    "Vui lòng chọn hai đối tác khác nhau để tạo hồ sơ Match Making."
                )

            # 3. Ràng buộc chống tạo trùng lặp cặp đối tác
            if lead.partner_id and lead.partner_id_2 and not lead.allow_duplicate:
                dup = lead._find_duplicate_lead()
                if dup:
                    raise ValidationError(
                        f"Cặp đối tác '{lead.partner_id.name}' và '{lead.partner_id_2.name}' "
                        f"đã có hồ sơ Match Making: '{dup.name}' (Giai đoạn: {dup.stage_id.name}).\n\n"
                        f"Hệ thống phát hiện trùng lặp (áp dụng cho cả 2 chiều A–B và B–A).\n"
                        f"Vui lòng xem và cập nhật hồ sơ đã tồn tại thay vì tạo mới, "
                        f"hoặc tích chọn 'Cho phép tạo trùng (ngoại lệ)' nếu đây là nhu cầu kết nối độc lập khác."
                    )

    @api.constrains("email_1", "email_2")
    def _check_email_format(self):
        """Kiểm tra tính hợp lệ của định dạng email ở cả hai bên."""
        email_regex = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
        for lead in self:
            if lead.email_1 and not email_regex.match(lead.email_1.strip()):
                raise ValidationError(
                    f"Email Bên A '{lead.email_1}' không hợp lệ. Vui lòng nhập đúng định dạng email (ví dụ: contact@example.com)!"
                )
            if lead.email_2 and not email_regex.match(lead.email_2.strip()):
                raise ValidationError(
                    f"Email Bên B '{lead.email_2}' không hợp lệ. Vui lòng nhập đúng định dạng email (ví dụ: contact@example.com)!"
                )

    # ============================================================
    # ONCHANGE: TỰ ĐỘNG LẤY EMAIL, SỐ ĐIỆN THOẠI & CẢNH BÁO TRÙNG
    # ============================================================

    @api.onchange("partner_id")
    def _onchange_partner_id(self):
        """Khi chọn Contact A, tự động điền email và số điện thoại Bên A."""
        if self.partner_id:
            self.email_1 = self.partner_id.email or False
            self.phone_1 = (
                self.partner_id.phone
                or getattr(self.partner_id, "mobile", False)
                or False
            )
        return self._check_onchange_duplicate_and_same_partner()

    @api.onchange("partner_id_2")
    def _onchange_partner_id_2(self):
        """Khi chọn Contact B, tự động điền email và số điện thoại Bên B."""
        if self.partner_id_2:
            self.email_2 = self.partner_id_2.email or False
            self.phone_2 = (
                self.partner_id_2.phone
                or getattr(self.partner_id_2, "mobile", False)
                or False
            )
        return self._check_onchange_duplicate_and_same_partner()

    def _check_onchange_duplicate_and_same_partner(self):
        """Hỗ trợ cảnh báo tức thì ngay trên giao diện khi chọn Contact."""
        if self.partner_id and self.partner_id_2:
            # 1. Kiểm tra trùng cùng 1 Contact
            if self.partner_id.id == self.partner_id_2.id:
                self.partner_id_2 = False
                self.email_2 = False
                self.phone_2 = False
                return {
                    "warning": {
                        "title": "Không hợp lệ!",
                        "message": "Contact A và Contact B không thể là cùng một đối tác/doanh nghiệp! Vui lòng chọn đối tác khác.",
                    }
                }

            # 2. Cảnh báo nếu đã có hồ sơ Match Making tồn tại (chiều A–B hoặc B–A)
            dup = self._find_duplicate_lead()
            if dup:
                return {
                    "warning": {
                        "title": "Cảnh báo trùng lặp hồ sơ Match Making!",
                        "message": (
                            f"Cặp đối tác '{self.partner_id.name}' và '{self.partner_id_2.name}' "
                            f"đã có hồ sơ Match Making: '{dup.name}' (Giai đoạn: {dup.stage_id.name}).\n\n"
                            f"Bạn có thể bấm nút 'Xem hồ sơ đã tồn tại' trên form để mở hồ sơ này thay vì tạo mới."
                        ),
                    }
                }
        return {}

    # ============================================================
    # TỰ ĐỘNG ĐẶT TÊN HỒ SƠ: MM{id} Company A Company B XSGT
    # ============================================================

    @classmethod
    def _format_lead_name(cls, lead_id, partner_1, partner_2):
        """Tạo tên hồ sơ theo quy tắc: MM{id} Company A Company B XSGT."""
        name_1 = (partner_1.name if partner_1 else "").strip() or "Company A"
        name_2 = (partner_2.name if partner_2 else "").strip() or "Company B"
        return f"MM{lead_id} {name_1} {name_2} XSGT"

    @api.model_create_multi
    def create(self, vals_list):
        """
        Override create:
        - Tự động điền email/phone nếu chưa có trong vals.
        - Tự động gán tên theo định dạng sau khi đã có ID thực tế.
        """
        for vals in vals_list:
            if vals.get("partner_id"):
                p1 = self.env["res.partner"].browse(vals["partner_id"])
                if not vals.get("email_1"):
                    vals["email_1"] = p1.email or False
                if not vals.get("phone_1"):
                    vals["phone_1"] = (
                        p1.phone or getattr(p1, "mobile", False) or False
                    )

            if vals.get("partner_id_2"):
                p2 = self.env["res.partner"].browse(vals["partner_id_2"])
                if not vals.get("email_2"):
                    vals["email_2"] = p2.email or False
                if not vals.get("phone_2"):
                    vals["phone_2"] = (
                        p2.phone or getattr(p2, "mobile", False) or False
                    )

        records = super(MmLead, self).create(vals_list)

        # Cập nhật tên tự động với ID thực tế
        for lead in records:
            new_name = self._format_lead_name(
                lead.id, lead.partner_id, lead.partner_id_2
            )
            lead.with_context(skip_name_update=True, tracking_disable=True).write(
                {"name": new_name}
            )

        return records

    def write(self, vals):
        """
        Override write:
        - Cập nhật lại tên hồ sơ khi thay đổi partner_id hoặc partner_id_2.
        - Sử dụng context skip_name_update để chống đệ quy vô hạn.
        """
        res = super(MmLead, self).write(vals)

        if not self.env.context.get("skip_name_update"):
            if "partner_id" in vals or "partner_id_2" in vals:
                for lead in self:
                    new_name = self._format_lead_name(
                        lead.id, lead.partner_id, lead.partner_id_2
                    )
                    if lead.name != new_name:
                        lead.with_context(
                            skip_name_update=True, tracking_disable=True
                        ).write({"name": new_name})

        return res

    # ============================================================
    # STAGE HELPERS
    # ============================================================

    @api.model
    def _default_stage_id(self):
        """Lấy stage mặc định 'New'."""
        stage = self.env.ref(
            "sgt_odoo_matchmaking.stage_new", raise_if_not_found=False
        )
        if not stage:
            stage = self.env["mm.stage"].search(
                [], order="sequence asc, id asc", limit=1
            )
        return stage.id if stage else False

    @api.model
    def _read_group_stage_ids(self, stages, domain):
        """Đảm bảo Kanban luôn hiển thị đầy đủ các stage theo sequence."""
        return self.env["mm.stage"].search([], order="sequence asc, id asc")
