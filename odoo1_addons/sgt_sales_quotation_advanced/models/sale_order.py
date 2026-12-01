# -*- coding: utf-8 -*-
import base64
import os
from datetime import timedelta
from odoo import api, fields, models


def _number_to_vietnamese_words(n):
    """Chuyển đổi số tiền thành chữ bằng tiếng Việt chuẩn ngữ pháp."""
    if n is None or n == 0:
        return 'Không'

    units = ['', ' nghìn', ' triệu', ' tỷ', ' nghìn tỷ', ' triệu tỷ']
    digits = ['không', 'một', 'hai', 'ba', 'bốn', 'năm', 'sáu', 'bảy', 'tám', 'chín']

    def read_group(g, is_first=False):
        h = g // 100
        t = (g % 100) // 10
        u = g % 10
        res = []
        if h > 0 or not is_first:
            res.append(digits[h] + ' trăm')
        if t > 1:
            res.append(digits[t] + ' mươi')
            if u == 1:
                res.append('mốt')
            elif u == 5:
                res.append('lăm')
            elif u > 0:
                res.append(digits[u])
        elif t == 1:
            res.append('mười')
            if u == 5:
                res.append('lăm')
            elif u > 0:
                res.append(digits[u])
        elif t == 0:
            if not is_first and u > 0:
                res.append('lẻ ' + digits[u])
            elif is_first and u > 0:
                res.append(digits[u])
        return ' '.join(res)

    parts = []
    num = int(abs(n))
    g_idx = 0
    while num > 0:
        group = num % 1000
        if group > 0:
            parts.append((group, g_idx))
        num //= 1000
        g_idx += 1

    if not parts:
        return 'Không'

    words = []
    for idx, (group, g_idx) in enumerate(reversed(parts)):
        is_first = (idx == 0)
        group_words = read_group(group, is_first)
        if group_words:
            words.append(group_words + units[g_idx])

    res_str = ' '.join(words).strip()
    return res_str.capitalize()


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    quotation_brand_style = fields.Selection([
        ('sgt_red', 'SaigonTrade Classic Red (#C0392B) - Chuẩn Thương Hiệu'),
        ('corporate_navy', 'Corporate Navy Blue (#1A252F) - Doanh Nghiệp Sang Trọng'),
        ('modern_emerald', 'Modern Emerald (#0F766E) - Hiện Đại & Bền Vững'),
        ('luxury_gold', 'VIP Luxury Gold (#854D0E) - Phân Khúc Cao Cấp'),
    ], string='Phong cách nhận diện (Brand Style)', default='sgt_red', required=True)

    customer_segment = fields.Selection([
        ('b2b', 'Khách hàng Doanh Nghiệp (B2B Enterprise)'),
        ('b2c', 'Khách hàng Bán Lẻ / Cá Nhân (Retail/B2C)'),
        ('vip', 'Đối Tác Chiến Lược / VIP Partner'),
        ('gov', 'Khối Cơ Quan Nhà Nước & Giáo Dục (Gov/Edu)'),
    ], string='Phân khúc khách hàng', default='b2b')

    quotation_validity_days = fields.Integer(
        string='Thời hạn hiệu lực (Ngày)',
        default=30,
        help='Số ngày hiệu lực của báo giá kể từ ngày lập'
    )

    payment_terms_note = fields.Text(
        string='Điều khoản thanh toán',
        default=(
            "1. Tạm ứng 50% tổng giá trị đơn hàng ngay sau khi xác nhận báo giá / ký kết hợp đồng.\n"
            "2. Thanh toán 50% còn lại trong vòng 07 ngày làm việc kể từ khi giao hàng và nghiệm thu đầy đủ hóa đơn chứng từ."
        )
    )

    warranty_terms_note = fields.Text(
        string='Chính sách bảo hành',
        default=(
            "1. Bảo hành chính hãng 12 tháng theo tiêu chuẩn kỹ thuật SaigonTrade.\n"
            "2. Hỗ trợ kỹ thuật 24/7, đổi mới thiết bị/linh kiện trong vòng 30 ngày nếu phát sinh lỗi từ nhà sản xuất."
        )
    )

    delivery_terms_note = fields.Text(
        string='Thời gian & Giao hàng',
        default="Giao hàng tận nơi tại địa chỉ bên mua trong vòng 24h - 48h làm việc kể từ thời điểm tiếp nhận đơn hàng."
    )

    company_bank_info = fields.Text(
        string='Thông tin tài khoản nhận thanh toán',
        default=(
            "Ngân Hàng TMCP Ngoại Thương Việt Nam (Vietcombank) - Chi nhánh Tân Bình\n"
            "Số tài khoản: 0071 0088 99999\n"
            "Chủ tài khoản: CÔNG TY CỔ PHẦN THƯƠNG MẠI SAIGONTRADE"
        )
    )

    quotation_verification_url = fields.Char(
        string='Đường dẫn QR Tra Cứu',
        compute='_compute_quotation_qr_url',
        store=True,
        readonly=False,
        help='URL được nhúng vào mã QR để khách hàng quét và kiểm tra tính xác thực của báo giá trực tuyến'
    )

    quotation_qr_code = fields.Binary(
        string='Mã QR Báo Giá',
        compute='_compute_quotation_qr_code'
    )

    quotation_qr_code_data_uri = fields.Char(
        string='QR Code Data URI',
        compute='_compute_quotation_qr_code'
    )

    amount_total_words = fields.Char(
        string='Tổng tiền bằng chữ',
        compute='_compute_amount_total_words'
    )

    saigontrade_logo_base64 = fields.Char(
        string='Logo SaigonTrade Base64',
        compute='_compute_saigontrade_logo'
    )

    print_product_image = fields.Boolean(
        string='In hình ảnh sản phẩm',
        default=True,
        help='Hiển thị cột hình ảnh minh họa sản phẩm trong bảng báo giá'
    )

    print_stamp_signature = fields.Boolean(
        string='Đóng dấu & Chữ ký điện tử',
        default=True,
        help='Hiển thị con dấu đỏ và chữ ký số xác thực của đại diện SaigonTrade'
    )

    signatory_title = fields.Char(
        string='Chức vụ người ký đại diện',
        default='GIÁM ĐỐC KINH DOANH'
    )

    signatory_name = fields.Char(
        string='Họ tên người ký đại diện',
        default='Nguyễn Quốc Thạnh'
    )

    @api.depends('name', 'access_token')
    def _compute_quotation_qr_url(self):
        for order in self:
            base_url = order.get_base_url() or "https://saigontrade.vn"
            if hasattr(order, 'get_portal_url'):
                try:
                    portal_path = order.get_portal_url()
                    order.quotation_verification_url = f"{base_url}{portal_path}"
                    continue
                except Exception:
                    pass
            order.quotation_verification_url = f"{base_url}/my/orders/{order.id}?access_token={order.access_token or order.name}"

    @api.depends('quotation_verification_url')
    def _compute_quotation_qr_code(self):
        for order in self:
            url = order.quotation_verification_url or f"https://saigontrade.vn/quote/{order.name}"
            try:
                barcode_png = self.env['ir.actions.report'].barcode('QR', url, width=150, height=150)
                b64 = base64.b64encode(barcode_png)
                order.quotation_qr_code = b64
                order.quotation_qr_code_data_uri = f"data:image/png;base64,{b64.decode('ascii')}"
            except Exception:
                order.quotation_qr_code = False
                order.quotation_qr_code_data_uri = ''

    @api.depends('amount_total', 'currency_id')
    def _compute_amount_total_words(self):
        for order in self:
            amount = order.amount_total or 0.0
            words = _number_to_vietnamese_words(amount)
            curr = order.currency_id.name or 'VND'
            if curr == 'VND':
                order.amount_total_words = f"{words} đồng chẵn."
            elif curr == 'USD':
                # check cents
                cents = int(round((amount - int(amount)) * 100))
                if cents > 0:
                    order.amount_total_words = f"{words} đô la Mỹ và {cents} cent."
                else:
                    order.amount_total_words = f"{words} đô la Mỹ chẵn."
            elif curr == 'EUR':
                order.amount_total_words = f"{words} Euro."
            else:
                order.amount_total_words = f"{words} {order.currency_id.currency_unit_label or curr}."

    def _compute_saigontrade_logo(self):
        # Read pre-packaged SaigonTrade logo base64
        logo_b64 = ''
        file_path = os.path.join(
            os.path.dirname(__file__),
            '..', 'static', 'src', 'img', 'logo_base64.txt'
        )
        if os.path.exists(file_path):
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    logo_b64 = f.read().strip()
            except Exception:
                pass
        for order in self:
            order.saigontrade_logo_base64 = logo_b64

    def action_print_sgt_quotation(self):
        """Kích hoạt in trực tiếp mẫu báo giá SaigonTrade Nâng Cao PDF."""
        return self.env.ref('sgt_sales_quotation_advanced.action_report_sgt_quotation').report_action(self)

    def get_brand_colors(self):
        """Trả về bảng màu tương ứng với phong cách thương hiệu được chọn."""
        self.ensure_one()
        palette = {
            'sgt_red': {
                'primary': '#c0392b',
                'secondary': '#962d22',
                'accent': '#e74c3c',
                'header_bg': '#c0392b',
                'header_text': '#ffffff',
                'light_bg': '#fdedec',
                'border': '#e0b4b4',
                'badge_bg': '#fbeae8',
                'badge_text': '#c0392b',
            },
            'corporate_navy': {
                'primary': '#1a252f',
                'secondary': '#2c3e50',
                'accent': '#2980b9',
                'header_bg': '#1a252f',
                'header_text': '#ffffff',
                'light_bg': '#ebf5fb',
                'border': '#bdc3c7',
                'badge_bg': '#e8f4f8',
                'badge_text': '#1a252f',
            },
            'modern_emerald': {
                'primary': '#0f766e',
                'secondary': '#115e59',
                'accent': '#14b8a6',
                'header_bg': '#0f766e',
                'header_text': '#ffffff',
                'light_bg': '#f0fdfa',
                'border': '#99f6e4',
                'badge_bg': '#ccfbf1',
                'badge_text': '#0f766e',
            },
            'luxury_gold': {
                'primary': '#854d0e',
                'secondary': '#713f12',
                'accent': '#ca8a04',
                'header_bg': '#854d0e',
                'header_text': '#ffffff',
                'light_bg': '#fefce8',
                'border': '#fef08a',
                'badge_bg': '#fef9c3',
                'badge_text': '#854d0e',
            },
        }
        return palette.get(self.quotation_brand_style, palette['sgt_red'])
