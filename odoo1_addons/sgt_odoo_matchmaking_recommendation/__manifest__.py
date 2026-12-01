{
    "name": "SGT Odoo Match Making Recommendation",
    "version": "1.0",
    "category": "Sales/CRM",
    "summary": "Đề xuất Top 10 doanh nghiệp phù hợp nhất dựa trên thuật toán Scoring (Task 20)",
    "description": """
Match Making Recommendation (Task 20)
=====================================
- Phân tích các thuộc tính Contact: Product Category, Product Details, Industry, Country, Event, Type Contact (Buyer/Seller).
- Thuật toán Scoring đa tiêu chí (tổng điểm tối đa 95):
  + Product Category: +30
  + Industry: +20
  + Event: +20
  + Type Contact (Buyer-Seller): +20
  + Country: +5
- Nút 'Find Matching Companies' trên form Contact đề xuất Top 10 doanh nghiệp tương thích nhất.
- Hiển thị xếp hạng, điểm số, và giải thích chi tiết lý do tương thích.
- Tích hợp 1-click tạo hồ sơ Match Making (Task 19) trực tiếp từ kết quả đề xuất.
    """,
    "author": "SGT",
    "depends": ["base", "contacts", "event"],
    "data": [
        "security/ir.model.access.csv",
        "views/mm_product_category_views.xml",
        "views/res_partner_views.xml",
        "wizard/mm_recommendation_wizard_views.xml",
        "views/mm_menus.xml",
    ],
    "demo": [
        "demo/mm_recommendation_demo.xml",
    ],
    "installable": True,
    "application": False,
    "license": "LGPL-3",
}
