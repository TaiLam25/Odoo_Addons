from odoo import api, fields, models


class MmProductCategory(models.Model):
    _name = "mm.product.category"
    _description = "Danh mục sản phẩm Match Making"
    _order = "sequence, name"

    name = fields.Char(
        string="Tên danh mục sản phẩm",
        required=True,
        translate=True,
        help="Ví dụ: Nông sản, Dệt may, Công nghệ thông tin, Thiết bị điện tử...",
    )
    code = fields.Char(
        string="Mã danh mục",
        help="Mã viết tắt chuẩn hóa, ví dụ: AGRI, TEXTILE, IT...",
    )
    sequence = fields.Integer(
        string="Thứ tự",
        default=10,
    )
    active = fields.Boolean(
        string="Đang hoạt động",
        default=True,
    )
    description = fields.Text(
        string="Mô tả ngành hàng / sản phẩm",
    )
    partner_ids = fields.Many2many(
        comodel_name="res.partner",
        relation="res_partner_mm_product_category_rel",
        column1="category_id",
        column2="partner_id",
        string="Doanh nghiệp thuộc danh mục",
    )
    partner_count = fields.Integer(
        string="Số doanh nghiệp",
        compute="_compute_partner_count",
    )

    def _compute_partner_count(self):
        for record in self:
            record.partner_count = len(record.partner_ids)
