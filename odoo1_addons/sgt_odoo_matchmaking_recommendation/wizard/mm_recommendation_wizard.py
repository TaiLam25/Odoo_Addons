from odoo import api, fields, models
from odoo.exceptions import UserError


class MmRecommendationWizard(models.TransientModel):
    _name = "mm.recommendation.wizard"
    _description = "Hộp thoại Đề xuất Match Making (Top 10)"

    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Contact nguồn (Source Contact)",
        required=True,
        readonly=True,
    )
    partner_name = fields.Char(
        related="partner_id.name",
        string="Tên Contact nguồn",
        readonly=True,
    )
    matchmaking_type = fields.Selection(
        related="partner_id.matchmaking_type",
        string="Loại Contact nguồn",
        readonly=True,
    )
    industry_id = fields.Many2one(
        related="partner_id.industry_id",
        string="Ngành nghề Contact nguồn",
        readonly=True,
    )
    country_id = fields.Many2one(
        related="partner_id.country_id",
        string="Quốc gia Contact nguồn",
        readonly=True,
    )
    product_category_ids = fields.Many2many(
        related="partner_id.product_category_ids",
        string="Danh mục sản phẩm Contact nguồn",
        readonly=True,
    )
    event_ids = fields.Many2many(
        related="partner_id.event_ids",
        string="Sự kiện tham gia Contact nguồn",
        readonly=True,
    )
    line_ids = fields.One2many(
        comodel_name="mm.recommendation.line",
        inverse_name="wizard_id",
        string="Danh sách đề xuất Top 10",
    )
    total_results = fields.Integer(
        string="Số kết quả phù hợp",
        compute="_compute_results_info",
    )
    has_results = fields.Boolean(
        string="Có kết quả đề xuất",
        compute="_compute_results_info",
    )

    @api.depends("line_ids")
    def _compute_results_info(self):
        for wizard in self:
            count = len(wizard.line_ids)
            wizard.total_results = count
            wizard.has_results = count > 0


class MmRecommendationLine(models.TransientModel):
    _name = "mm.recommendation.line"
    _description = "Dòng kết quả đề xuất Match Making"
    _order = "rank asc, score desc"

    wizard_id = fields.Many2one(
        comodel_name="mm.recommendation.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    rank = fields.Integer(
        string="Thứ hạng (Rank)",
        readonly=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Doanh nghiệp / Contact",
        required=True,
        readonly=True,
    )
    score = fields.Integer(
        string="Điểm tương thích",
        readonly=True,
        help="Tổng điểm tương thích trên thang điểm 95.",
    )
    reasons = fields.Text(
        string="Lý do đề xuất (Matching Reasons)",
        readonly=True,
        help="Chi tiết các tiêu chí khớp giữa hai bên.",
    )
    industry_id = fields.Many2one(
        comodel_name="res.partner.industry",
        string="Ngành nghề",
        readonly=True,
    )
    country_id = fields.Many2one(
        comodel_name="res.country",
        string="Quốc gia",
        readonly=True,
    )
    matchmaking_type = fields.Selection(
        selection=[
            ("buyer", "Buyer"),
            ("seller", "Seller"),
            ("both", "Both"),
        ],
        string="Loại đối tác",
        readonly=True,
    )
    product_category_ids = fields.Many2many(
        comodel_name="mm.product.category",
        string="Danh mục sản phẩm",
        readonly=True,
    )

    # ============================================================
    # HÀNH ĐỘNG TƯƠNG TÁC TỪ DÒNG ĐỀ XUẤT
    # ============================================================

    def action_open_contact(self):
        """Mở form Contact của doanh nghiệp được đề xuất."""
        self.ensure_one()
        return {
            "name": f"Chi tiết Contact: {self.partner_id.name}",
            "type": "ir.actions.act_window",
            "res_model": "res.partner",
            "res_id": self.partner_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_create_matchmaking(self):
        """
        Tích hợp Task 19: Tạo hồ sơ Match Making (mm.lead) giữa Contact nguồn và Ứng viên này:
        - Kiểm tra xem module Task 19 (model mm.lead) có sẵn trong hệ thống không.
        - Kiểm tra trùng lặp hồ sơ trước khi tạo.
        - Nếu đã có hồ sơ, mở hồ sơ cũ kèm thông báo.
        - Nếu chưa có, tạo hồ sơ mới và mở Form View.
        """
        self.ensure_one()
        if "mm.lead" not in self.env:
            raise UserError(
                "Chức năng tạo hồ sơ Match Making yêu cầu cài đặt module 'sgt_odoo_matchmaking' (Task 19)."
            )

        source_partner = self.wizard_id.partner_id
        target_partner = self.partner_id

        # Kiểm tra trùng lặp cặp đối tác (cả 2 chiều)
        dup_domain = [
            "|",
            "&", ("partner_id", "=", source_partner.id), ("partner_id_2", "=", target_partner.id),
            "&", ("partner_id", "=", target_partner.id), ("partner_id_2", "=", source_partner.id),
        ]
        existing_lead = self.env["mm.lead"].search(dup_domain, limit=1)

        if existing_lead:
            return {
                "name": f"Hồ sơ Match Making: {existing_lead.name}",
                "type": "ir.actions.act_window",
                "res_model": "mm.lead",
                "res_id": existing_lead.id,
                "view_mode": "form",
                "target": "current",
            }

        # Tạo mới hồ sơ Match Making
        new_lead = self.env["mm.lead"].create({
            "partner_id": source_partner.id,
            "partner_id_2": target_partner.id,
        })

        return {
            "name": f"Hồ sơ Match Making: {new_lead.name}",
            "type": "ir.actions.act_window",
            "res_model": "mm.lead",
            "res_id": new_lead.id,
            "view_mode": "form",
            "target": "current",
        }
