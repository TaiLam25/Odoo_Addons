# Gearea CRM Stage Age (Odoo 19)

Tô màu badge số ngày deal nằm ở stage hiện tại, dựa trên lịch sử của `gearea_crm_stage_history`.

- Xanh: < 5 ngày | Vàng: 5–13 ngày | Đỏ: >= 14 ngày
- Kéo nhầm rồi kéo về trong 60 phút: không reset số ngày
- Won / Lost / lưu trữ: không hiện badge
- Cron mỗi giờ tính lại số ngày
- Deal Won: badge "Won sau Xd Yh" = thời gian từ lúc tạo deal đến lúc vào stage Won

Ngưỡng chỉnh trong Settings > Technical > System Parameters:
`gearea_crm_stage_age.yellow_days`, `gearea_crm_stage_age.red_days`, `gearea_crm_stage_age.grace_minutes`

## Cài đặt
1. (Chỉ geareademo) Gỡ module `sgt_crm_sync` trước — xem hướng dẫn kèm.
2. Chép thư mục `gearea_crm_stage_age` vào thư mục addons (cạnh `gearea_crm_stage_history`).
3. Restart Odoo.
4. Apps > Update Apps List > tìm `gearea_crm_stage_age` > Activate.
