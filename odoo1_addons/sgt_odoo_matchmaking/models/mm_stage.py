from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MmStage(models.Model):
    _name = "mm.stage"
    _description = "Giai đoạn Match Making"
    _order = "sequence, id"

    name = fields.Char(
        string="Tên giai đoạn",
        required=True,
        translate=True,
    )

    @api.constrains("name")
    def _check_name(self):
        for stage in self:
            if not stage.name or not stage.name.strip():
                raise ValidationError("Tên giai đoạn là trường bắt buộc và không được để trống!")
    sequence = fields.Integer(
        string="Thứ tự",
        default=1,
        help="Thứ tự hiển thị các giai đoạn trên Kanban và quy trình.",
    )
    fold = fields.Boolean(
        string="Thu gọn trên Kanban",
        default=False,
        help="Giai đoạn này sẽ được thu gọn mặc định trên Kanban view.",
    )
    active = fields.Boolean(
        string="Đang hoạt động",
        default=True,
    )
    requirements = fields.Text(
        string="Yêu cầu giai đoạn",
        help="Mô tả tiêu chí cần đạt để chuyển sang giai đoạn tiếp theo.",
    )
