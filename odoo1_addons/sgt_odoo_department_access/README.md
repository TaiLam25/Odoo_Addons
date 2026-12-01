# SGT Odoo Department Access Control (sgt_odoo_department_access)

## 1. Giới thiệu tổng quan
Module **SGT Odoo Department Access Control** (`sgt_odoo_department_access`) được thiết kế cho **Odoo 19** nhằm cung cấp giải pháp phân quyền người dùng chuyên sâu, phân cấp theo **Chức năng lớn (Modules/Apps)** và **Tab nhỏ (Submenus/Tabs/Actions)**, gắn liền với **Thông tin mặc định của User (Phòng ban & Chức vụ)**.

### Mục tiêu kiến trúc đáp ứng:
1. **Thông tin người dùng mặc định**: Mỗi User có sẵn thông tin Phòng ban (`department_id`), Chức vụ (`job_id`), và Chức danh (`job_title`).
2. **Phân quyền đa tầng (Chức năng lớn & Tab nhỏ)**: Admin có thể chọn User $\rightarrow$ chọn các Chức năng được vào $\rightarrow$ chọn chi tiết các Tab nhỏ bên trong từng chức năng.
3. **Mẫu phân quyền theo Chức vụ (Job Role Template)**: Cho phép tạo sẵn mẫu quyền cho từng chức vụ (VD: Nhân viên Sales, Chuyên viên HR, Trưởng phòng) để áp dụng nhanh 1-click.
4. **Mở rộng dễ dàng trong tương lai (Future-Proof & Dynamic)**: Khi hệ thống cài thêm module hoặc tạo thêm menu/tab mới, Admin chỉ cần bấm **"Đồng bộ Chức năng & Tab từ Hệ thống"** hoặc tự thêm bằng tay trên giao diện mà không cần sửa code.
5. **Trực tiếp ẩn chức năng không có quyền (Direct Hide)**: Thay vì hiện toàn bộ menu rồi báo lỗi 'Bạn không có quyền', hệ thống trực tiếp ẩn các Chức năng lớn (Apps) và Tab nhỏ (Submenus) mà người dùng không được cấp quyền. Giao diện người dùng gọn gàng, đúng phạm vi công việc.
6. **Bảo vệ Admin 100% (Fail-Safe)**: Ngăn chặn tuyệt đối việc hạn chế quyền Quản trị viên tối cao.

---

## 2. Mô hình Dữ liệu Phân quyền (Data Models)

```mermaid
erDiagram
    HR_DEPARTMENT ||--o{ RES_USERS : "thuộc phòng ban"
    HR_JOB ||--o{ RES_USERS : "giữ chức vụ"
    SGT_JOB_ROLE_TEMPLATE ||--o{ RES_USERS : "áp dụng mẫu"
    
    SGT_APP_FEATURE ||--o{ SGT_APP_TAB : "chứa các tab nhỏ"
    RES_USERS }o--o{ SGT_APP_FEATURE : "chức năng được cấp"
    RES_USERS }o--o{ SGT_APP_TAB : "tab nhỏ được cấp"
    
    SGT_JOB_ROLE_TEMPLATE }o--o{ SGT_APP_FEATURE : "chức năng mẫu"
    SGT_JOB_ROLE_TEMPLATE }o--o{ SGT_APP_TAB : "tab mẫu"
```

### Các model chính:
- **`sgt.app.feature` (Chức năng lớn)**: Quản lý các phân hệ lớn (CRM, Social CRM, HRM, Employees, Contacts, Events, Website, v.v.).
- **`sgt.app.tab` (Tab nhỏ)**: Quản lý trực tiếp các Tab nhỏ trên thanh điều hướng của từng ứng dụng (VD: trong CRM có *Sales*, *Leads*, *CRM Analytics*, *Reporting*, *Configuration*; trong HRM có *Employees*, *CV Scanner*, *Stages*, *Configuration*). Đã loại bỏ các menu con cấp sâu để giao diện cấu hình gọn gàng, rõ ràng.
- **`sgt.job.role.template` (Mẫu phân quyền theo Chức vụ)**: Bộ quyền mẫu gắn với từng vị trí công việc (`Trưởng phòng`, `Phó phòng`, `Staff`) theo từng phòng ban (`IT`, `MARKETING`, `HR`, `SALE`).
- **`res.users` (Mở rộng)**:
  - `department_id`: Phòng ban (IT, MARKETING, HR, SALE)
  - `job_id`: Chức vụ (Trưởng phòng, Phó phòng, Staff)
  - `job_title`: Chức danh công việc
  - `allowed_feature_ids`: Danh sách chức năng lớn được cấp
  - `allowed_tab_ids`: Danh sách tab nhỏ được cấp

---

## 3. Danh sách tài khoản kiểm thử có sẵn

| Tên người dùng | Tên đăng nhập | Mật khẩu | Phòng ban | Chức vụ | Chức năng được cấp | Tab nhỏ được cấp |
|---|---|---|---|---|---|---|
| **Trần Văn Kinh Doanh** | `test_sales@sgt.vn` | `a246789@@` | `SALE` | `Staff` | CRM, Social CRM, Contacts, Calendar, Discuss | 17 tabs (Sales, Leads, Deals,...) - Bị chặn Configuration, Reporting |
| **Nguyễn Thị Nhân Sự** | `test_hr@sgt.vn` | `a246789@@` | `HR` | `Staff` | HRM, Employees, Contacts, Calendar, Discuss | 14 tabs (Employees, CV Scanner, Stages,...) - Bị chặn Configuration, Reporting |
| **Mitchell Admin** | `admin` | `a246789@@` | *(Toàn quyền)* | `Trưởng phòng` | *(Toàn bộ 12 Chức năng)* | *(Toàn bộ 54 Tabs)* |

---

## 4. Hướng dẫn sử dụng tính năng Phân quyền cho Admin

### 4.1. Mở màn hình Phân quyền người dùng
1. Đăng nhập với tài khoản **`admin`**.
2. Vào **Cài đặt (Settings)** $\rightarrow$ Menu **Phân quyền Phòng ban**:
   - **Phân quyền Người dùng (Users)**: Hiển thị danh sách nhân sự với đầy đủ cột *Phòng ban*, *Chức vụ*, *Số chức năng*, *Số tab*.
   - **Quản lý Chức năng & Tab**: Xem toàn bộ các Chức năng lớn và Tab nhỏ trong hệ thống.
   - **Mẫu quyền theo Chức vụ**: Cấu hình các bộ quyền mẫu.

### 4.2. Thao tác Phân quyền cho một User bất kỳ
1. Mở một tài khoản User (ví dụ: `Trần Văn Kinh Doanh`).
2. Mở tab **Phân quyền Chức năng & Tab con**:
   - **Mục 1 (Thông tin mặc định)**: Chọn Phòng ban (`Sales`) và Chức vụ (`Nhân viên Kinh doanh`).
   - **Mục 2 (Áp dụng nhanh)**: Có thể chọn *Mẫu phân quyền theo Chức vụ* và bấm nút **"Áp dụng Mẫu Chức vụ"** $\rightarrow$ Hệ thống tự động điền các Chức năng và Tab tương ứng.
   - **Mục 3 (Chọn Chức năng)**: Chọn các Chức năng lớn mà user được vào (VD: CRM, Contacts).
     - Bấm nút **"Chọn tất cả Tab của các Chức năng đã chọn"** để tự động tick tất cả tab con.
   - **Mục 4 (Chọn lọc Tab nhỏ)**: Admin có thể tick thêm hoặc xóa bớt từng tab cụ thể trong bảng danh sách Tab (ví dụ: chỉ cho xem tab *My Pipeline*, không cho xem tab *Reporting / Leads*).
3. Bấm **Lưu (Save)**. Quyền hạn có hiệu lực ngay lập tức.

### 4.3. Cách mở rộng khi có thêm Chức năng hoặc Tab mới trong tương lai
Khi cài thêm module mới (ví dụ: Kho hàng, Kế toán, Sản xuất,...) hoặc thêm menu mới:
1. Vào **Cài đặt $\rightarrow$ Phân quyền Phòng ban $\rightarrow$ Quản lý Chức năng & Tab**.
2. Nhấn nút **"Đồng bộ Chức năng & Tab từ Hệ thống"**.
3. Hệ thống sẽ tự động quét toàn bộ menu hệ thống và tạo mới các Feature và Tab tương ứng.
4. Ngoài ra, Admin có thể bấm **Tạo mới (New)** để tự tay định nghĩa thêm bất kỳ chức năng hoặc tab nào tùy ý.

---

## 5. Hướng dẫn kiểm thử thực tế trên trình duyệt

Truy cập: `http://localhost:8070`

### Kịch bản 1: Kiểm thử tài khoản Sales (`test_sales@sgt.vn` / `a246789@@`)
1. **Giao diện:** Chỉ thấy các ứng dụng được phân quyền (CRM, Social CRM, Sales KPI, Danh bạ, Thảo luận, Lịch).
2. **Ẩn trực tiếp:** Các ứng dụng không thuộc thẩm quyền như HRM, Nhân viên, Cài đặt, Apps bị ẩn hoàn toàn, không xuất hiện trên thanh điều hướng hay App Switcher.
3. **Tab con trong CRM:** Chỉ thấy các tab được cấp (Pipeline, Leads,...). Các tab như Configuration, Reporting bị ẩn trực tiếp.

### Kịch bản 2: Kiểm thử tài khoản HR (`test_hr@sgt.vn` / `a246789@@`)
1. **Giao diện:** Chỉ thấy các ứng dụng được phân quyền (HRM, Nhân viên, Danh bạ, Thảo luận, Lịch).
2. **Ẩn trực tiếp:** Các ứng dụng không thuộc thẩm quyền như CRM, Social CRM, Sales KPI, Cài đặt, Apps bị ẩn hoàn toàn.

### Kịch bản 3: Thử nghiệm phân quyền lọc từng Tab nhỏ
1. Đăng nhập Admin $\rightarrow$ Mở user `Trần Văn Kinh Doanh`.
2. Trong tab **Phân quyền Chức năng & Tab con**, xóa bớt tab **Sales / Teams** hoặc **Reporting**.
3. Đăng nhập lại user Sales $\rightarrow$ Tab bị hạn chế trực tiếp biến mất khỏi thanh điều hướng của CRM, không hiển thị bất kỳ thông báo lỗi nào.
