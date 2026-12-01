# -*- coding: utf-8 -*-
{
    'name': 'SGT Advanced Sales Quotation PDF (SaigonTrade)',
    'version': '19.0.1.0.0',
    'category': 'Sales/Sales',
    'summary': 'Thiết kế mẫu báo giá chuyên nghiệp cho SaigonTrade với logo, thông tin khách, sản phẩm, điều khoản và QR',
    'description': """
Mẫu Báo Giá Bán Hàng Nâng Cao SaigonTrade (PDF QWeb)
===================================================
- Thiết kế mẫu báo giá chuyên nghiệp chuẩn nhận diện thương hiệu SaigonTrade (tone đỏ #c0392b / navy #1a252f).
- Hỗ trợ tiếng Việt đầy đủ (UTF-8, font chữ sắc nét, đọc số tiền thành chữ tiếng Việt).
- Format số tiền chuẩn hóa (tiền tệ, phân cách hàng nghìn, định dạng VND/USD).
- QR code link tới báo giá (QR link quotation / portal verification link).
- Footer đầy đủ: điều khoản thanh toán, bảo hành, giao hàng, tài khoản ngân hàng, hiệu lực báo giá, chữ ký đại diện hai bên (Khách hàng & SaigonTrade).
- Template theo brand/customer segment (cho phép cấu hình chọn layout phong cách thương hiệu và phân khúc khách hàng).
    """,
    'author': 'SaigonTrade',
    'website': 'https://saigontrade.vn',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'sale',
    ],
    'data': [
        'reports/quotation_paperformat.xml',
        'reports/quotation_report_action.xml',
        'reports/quotation_report_template.xml',
        'views/sale_order_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
