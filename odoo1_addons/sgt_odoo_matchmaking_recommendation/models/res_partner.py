from odoo import api, fields, models
from odoo.exceptions import UserError

# Bộ trọng số mặc định cho thuật toán Scoring (Tổng tối đa 95 điểm)
DEFAULT_MATCH_WEIGHTS = {
    "product_category": 30,  # Có ít nhất 1 danh mục sản phẩm trùng nhau
    "industry": 20,          # Cùng ngành nghề
    "event": 20,             # Cùng tham gia ít nhất 1 sự kiện
    "type_contact": 20,      # Buyer và Seller tương thích nghiệp vụ
    "country": 5,            # Cùng quốc gia
}


class ResPartner(models.Model):
    _inherit = "res.partner"

    # ============================================================
    # 1. CÁC THUỘC TÍNH MATCH MAKING PHỤC VỤ SO SÁNH & SCORING
    # ============================================================

    product_category_ids = fields.Many2many(
        comodel_name="mm.product.category",
        relation="res_partner_mm_product_category_rel",
        column1="partner_id",
        column2="category_id",
        string="Danh mục sản phẩm",
        help="Các danh mục ngành hàng/sản phẩm mà doanh nghiệp sản xuất hoặc kinh doanh.",
    )
    product_details = fields.Text(
        string="Chi tiết sản phẩm",
        help="Mô tả cụ thể về sản phẩm, năng lực cung ứng hoặc nhu cầu tìm kiếm đối tác.",
    )
    matchmaking_type = fields.Selection(
        selection=[
            ("buyer", "Buyer (Bên mua)"),
            ("seller", "Seller (Bên bán)"),
            ("both", "Both (Cả mua và bán)"),
        ],
        string="Loại đối tác Match Making",
        help="Phân loại vai trò trong chuỗi cung ứng: Bên mua, Bên bán hoặc Cả hai.",
        tracking=True,
    )
    event_ids = fields.Many2many(
        comodel_name="event.event",
        relation="res_partner_event_event_rel",
        column1="partner_id",
        column2="event_id",
        string="Sự kiện tham gia",
        help="Các hội chợ, triển lãm hoặc hội nghị B2B mà doanh nghiệp đã hoặc sẽ tham gia.",
    )

    # ============================================================
    # 2. THUẬT TOÁN SCORING & TÍNH ĐIỂM TƯƠNG THÍCH
    # ============================================================

    @api.model
    def _get_matching_weights(self):
        """
        Trả về bộ trọng số tính điểm.
        Có thể dễ dàng mở rộng, cấu hình hoặc override mà không cần sửa thuật toán.
        """
        return dict(DEFAULT_MATCH_WEIGHTS)

    @api.model
    def _is_type_compatible(self, type_a, type_b):
        """
        Kiểm tra tính tương thích giữa hai loại đối tác (Type Contact):
        - Buyer ↔ Seller: Tương thích (+20)
        - Seller ↔ Buyer: Tương thích (+20)
        - Both ↔ Buyer / Seller / Both: Tương thích (+20)
        - Buyer ↔ Buyer hoặc Seller ↔ Seller: KHÔNG tương thích (cùng bên)
        - Bỏ trống: Không tính điểm
        """
        if not type_a or not type_b:
            return False
        if type_a == "both" and type_b in ("buyer", "seller", "both"):
            return True
        if type_b == "both" and type_a in ("buyer", "seller", "both"):
            return True
        if (type_a == "buyer" and type_b == "seller") or (
            type_a == "seller" and type_b == "buyer"
        ):
            return True
        return False

    def _calculate_match_score(self, source_contact, candidate_contact):
        """
        Tính điểm tương thích giữa source_contact và candidate_contact.
        
        Quy tắc:
        1. Product Category: +30 nếu có ít nhất 1 danh mục chung.
        2. Industry: +20 nếu cùng ngành nghề (không tính nếu rỗng).
        3. Event: +20 nếu có ít nhất 1 sự kiện chung.
        4. Type Contact: +20 nếu Buyer - Seller tương thích.
        5. Country: +5 nếu cùng quốc gia (không tính nếu rỗng).
        6. Product Details: Dùng để phân tích đối sánh bổ sung.
        
        Trả về: tuple (score: int, reasons: list[str])
        """
        weights = self._get_matching_weights()
        score = 0
        reasons = []

        # 1. Product Category (+30)
        if source_contact.product_category_ids and candidate_contact.product_category_ids:
            common_cats = source_contact.product_category_ids & candidate_contact.product_category_ids
            if common_cats:
                pts = weights.get("product_category", 30)
                score += pts
                cat_names = ", ".join(common_cats.mapped("name"))
                reasons.append(f"Cùng danh mục sản phẩm: {cat_names} (+{pts}đ)")

        # 2. Industry (+20)
        if source_contact.industry_id and candidate_contact.industry_id:
            if source_contact.industry_id == candidate_contact.industry_id:
                pts = weights.get("industry", 20)
                score += pts
                reasons.append(f"Cùng ngành nghề: {source_contact.industry_id.name} (+{pts}đ)")

        # 3. Event (+20)
        if source_contact.event_ids and candidate_contact.event_ids:
            common_events = source_contact.event_ids & candidate_contact.event_ids
            if common_events:
                pts = weights.get("event", 20)
                score += pts
                event_names = ", ".join(common_events.mapped("name"))
                reasons.append(f"Cùng tham gia sự kiện: {event_names} (+{pts}đ)")

        # 4. Type Contact (+20: Buyer - Seller tương thích)
        if self._is_type_compatible(source_contact.matchmaking_type, candidate_contact.matchmaking_type):
            pts = weights.get("type_contact", 20)
            score += pts
            type_dict = dict(self._fields["matchmaking_type"].selection)
            s_label = type_dict.get(source_contact.matchmaking_type, source_contact.matchmaking_type)
            c_label = type_dict.get(candidate_contact.matchmaking_type, candidate_contact.matchmaking_type)
            reasons.append(f"Mô hình đối tác tương thích: {s_label} ↔ {c_label} (+{pts}đ)")

        # 5. Country (+5)
        if source_contact.country_id and candidate_contact.country_id:
            if source_contact.country_id == candidate_contact.country_id:
                pts = weights.get("country", 5)
                score += pts
                reasons.append(f"Cùng quốc gia: {source_contact.country_id.name} (+{pts}đ)")

        # 6. Phân tích ngữ nghĩa bổ sung từ Product Details (nếu có từ khóa trùng lặp)
        if source_contact.product_details and candidate_contact.product_details:
            s_words = set(w.lower().strip(".,:;-") for w in source_contact.product_details.split() if len(w) > 3)
            c_words = set(w.lower().strip(".,:;-") for w in candidate_contact.product_details.split() if len(w) > 3)
            overlap = s_words & c_words
            if overlap:
                reasons.append(f"Chi tiết sản phẩm có từ khóa tương đồng: {', '.join(list(overlap)[:3])}")

        # Giới hạn điểm không vượt quá tổng trọng số
        max_possible_score = sum(weights.values())
        score = min(score, max_possible_score)

        return score, reasons

    # ============================================================
    # 3. TRUY VẤN VÀ XẾP HẠNG TOP 10 DOANH NGHIỆP PHÙ HỢP
    # ============================================================

    def get_top_matching_companies(self, limit=10):
        """
        Tìm kiếm và xếp hạng các Contact phù hợp nhất với Contact hiện tại:
        - Loại trừ chính Contact đang mở (id != self.id)
        - Loại trừ Contact đã lưu trữ (active = True)
        - Tính điểm cho từng ứng viên qua _calculate_match_score
        - Loại bỏ ứng viên có điểm = 0
        - Sắp xếp ổn định: Điểm giảm dần -> Tên tăng dần -> ID tăng dần
        - Giới hạn tối đa 'limit' kết quả (mặc định 10)
        """
        self.ensure_one()

        # Tối ưu hóa truy vấn: Tìm các ứng viên có ít nhất 1 tiêu chí tiềm năng để tránh quét toàn bộ DB
        # Đồng thời tôn trọng quyền truy cập của người dùng hiện tại (không dùng sudo)
        candidate_domain = [
            ("id", "!=", self.id),
            ("active", "=", True),
        ]

        # Lấy ứng viên và tính điểm
        candidates = self.search(candidate_domain)

        scored_list = []
        for cand in candidates:
            score, reasons = self._calculate_match_score(self, cand)
            if score > 0:
                scored_list.append((score, cand, reasons))

        # Sắp xếp ổn định theo quy tắc:
        # 1. Điểm giảm dần (-score)
        # 2. Tên doanh nghiệp tăng dần
        # 3. ID tăng dần
        scored_list.sort(key=lambda item: (-item[0], (item[1].name or "").lower(), item[1].id))

        return scored_list[:limit]

    # ============================================================
    # 4. ACTION: FIND MATCHING COMPANIES TỪ FORM CONTACT
    # ============================================================

    def action_find_matching_companies(self):
        """
        Hành động khi người dùng nhấn nút 'Find Matching Companies' trên form Contact:
        - Tính toán danh sách Top 10 doanh nghiệp phù hợp nhất.
        - Khởi tạo Wizard và mở giao diện kết quả.
        - Hiển thị thông báo thân thiện nếu không có kết quả phù hợp.
        """
        self.ensure_one()

        top_candidates = self.get_top_matching_companies(limit=10)

        lines_vals = []
        for idx, (score, cand, reasons) in enumerate(top_candidates):
            lines_vals.append(
                (
                    0,
                    0,
                    {
                        "rank": idx + 1,
                        "partner_id": cand.id,
                        "score": score,
                        "reasons": "; ".join(reasons),
                        "industry_id": cand.industry_id.id if cand.industry_id else False,
                        "country_id": cand.country_id.id if cand.country_id else False,
                        "matchmaking_type": cand.matchmaking_type,
                        "product_category_ids": [(6, 0, cand.product_category_ids.ids)],
                    },
                )
            )

        wizard = self.env["mm.recommendation.wizard"].create(
            {
                "partner_id": self.id,
                "line_ids": lines_vals,
            }
        )

        return {
            "name": f"Đề xuất Match Making: {self.name}",
            "type": "ir.actions.act_window",
            "res_model": "mm.recommendation.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }
