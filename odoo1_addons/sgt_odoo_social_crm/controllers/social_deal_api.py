import json
import logging

from odoo import fields, http
from odoo.http import request

_logger = logging.getLogger(__name__)


class SGTSocialDealAPI(http.Controller):

    # =========================================================
    # CONFIG
    # =========================================================

    def _get_api_key(self):
        return request.env["ir.config_parameter"].sudo().get_param(
            "sgt_social_crm.api_key"
        )

    def _get_allowed_origins(self):
        value = request.env["ir.config_parameter"].sudo().get_param(
            "sgt_social_crm.allowed_origins",
            "",
        )

        return [
            origin.strip()
            for origin in value.split(",")
            if origin.strip()
        ]

    # =========================================================
    # CORS
    # =========================================================

    def _get_request_origin(self):
        return request.httprequest.headers.get("Origin", "")

    def _get_cors_headers(self):
        origin = self._get_request_origin()
        allowed_origins = self._get_allowed_origins()

        headers = [
            ("Vary", "Origin"),
            (
                "Access-Control-Allow-Headers",
                "Content-Type, X-API-Key",
            ),
            (
                "Access-Control-Allow-Methods",
                "POST, OPTIONS",
            ),
        ]

        if origin and origin in allowed_origins:
            headers.append(
                ("Access-Control-Allow-Origin", origin)
            )

        return headers

    # =========================================================
    # JSON RESPONSE
    # =========================================================

    def _json_response(self, data, status=200):
        headers = [
            ("Content-Type", "application/json"),
        ]

        headers.extend(self._get_cors_headers())

        return request.make_response(
            json.dumps(data),
            headers=headers,
            status=status,
        )

    # =========================================================
    # API KEY AUTHENTICATION
    # =========================================================

    def _check_api_key(self):
        configured_api_key = self._get_api_key()

        if not configured_api_key:
            return {
                "valid": False,
                "status": 500,
                "error": "API key is not configured on server.",
            }

        request_api_key = request.httprequest.headers.get(
            "X-API-Key"
        )

        if not request_api_key:
            return {
                "valid": False,
                "status": 401,
                "error": "Missing X-API-Key header.",
            }

        if request_api_key != configured_api_key:
            return {
                "valid": False,
                "status": 401,
                "error": "Invalid API key.",
            }

        return {
            "valid": True,
        }

    # =========================================================
    # API DOCUMENTATION UI
    # =========================================================

    @http.route(
        "/social_deal/docs",
        type="http",
        auth="none",
        methods=["GET"],
        csrf=False,
    )
    def api_docs(self, **kwargs):
        configured_key = self._get_api_key() or ""
        html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SGT Social CRM Deal - API Documentation</title>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/bootstrap/5.3.2/css/bootstrap.min.css">
    <style>
        body {{ background-color: #f8f9fa; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
        .api-header {{ background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%); color: white; padding: 2.5rem 0; margin-bottom: 2rem; }}
        .badge-method {{ font-size: 0.9rem; padding: 0.4rem 0.8rem; font-weight: 600; }}
        .card {{ border-radius: 10px; border: 1px solid #e2e8f0; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05); margin-bottom: 1.5rem; }}
        .card-header {{ background-color: #ffffff; border-bottom: 1px solid #e2e8f0; font-weight: 600; padding: 1rem 1.25rem; }}
        pre {{ background: #1e1e2e; color: #cdd6f4; padding: 1rem; border-radius: 8px; font-size: 0.875rem; }}
        code {{ color: #e11d48; }}
        .table th {{ background-color: #f1f5f9; color: #475569; }}
        .nav-tabs .nav-link.active {{ font-weight: 600; border-bottom: 2px solid #0284c7; color: #0284c7; }}
    </style>
</head>
<body>
    <header class="api-header">
        <div class="container">
            <span class="badge bg-primary mb-2">REST API v1.0</span>
            <h1 class="h2 mb-1">SGT Social CRM Deal API</h1>
            <p class="mb-0 text-light opacity-75">Tài liệu và công cụ kiểm thử trực tiếp REST API tích hợp khách hàng từ Facebook & TikTok vào Odoo 19 CRM</p>
        </div>
    </header>

    <div class="container pb-5">
        <div class="row">
            <div class="col-lg-8">
                <!-- Endpoint Card -->
                <div class="card">
                    <div class="card-header d-flex align-items-center justify-content-between">
                        <div class="d-flex align-items-center gap-2">
                            <span class="badge bg-success badge-method">POST</span>
                            <span class="font-monospace fs-5">/social_deal/create</span>
                        </div>
                        <span class="badge bg-secondary">auth="none"</span>
                    </div>
                    <div class="card-body">
                        <p class="card-text text-muted">Nhận thông tin khách hàng và bài viết từ mạng xã hội (Facebook/TikTok) để tạo hoặc cập nhật CRM Deal (<code>crm.lead</code>) cùng Social Log.</p>
                        
                        <h6 class="fw-bold mt-4">HTTP Headers</h6>
                        <div class="table-responsive">
                            <table class="table table-bordered align-middle">
                                <thead>
                                    <tr><th>Header</th><th>Bắt buộc</th><th>Mô tả</th><th>Ví dụ</th></tr>
                                </thead>
                                <tbody>
                                    <tr>
                                        <td><code>Content-Type</code></td>
                                        <td><span class="badge bg-danger">Có</span></td>
                                        <td>Định dạng dữ liệu gửi lên</td>
                                        <td><code>application/json</code></td>
                                    </tr>
                                    <tr>
                                        <td><code>X-API-Key</code></td>
                                        <td><span class="badge bg-danger">Có</span></td>
                                        <td>Khóa xác thực API</td>
                                        <td><code>{configured_key}</code></td>
                                    </tr>
                                    <tr>
                                        <td><code>Origin</code></td>
                                        <td><span class="badge bg-secondary">Tùy chọn</span></td>
                                        <td>Dành cho CORS browser request</td>
                                        <td><code>http://localhost:3000</code></td>
                                    </tr>
                                </tbody>
                            </table>
                        </div>

                        <h6 class="fw-bold mt-4">Request Body (JSON Schema)</h6>
                        <div class="table-responsive">
                            <table class="table table-bordered align-middle">
                                <thead>
                                    <tr><th>Trường (Field)</th><th>Kiểu</th><th>Bắt buộc</th><th>Mô tả</th></tr>
                                </thead>
                                <tbody>
                                    <tr>
                                        <td><code>x_social_platform</code></td>
                                        <td><code>string</code></td>
                                        <td><span class="badge bg-danger">Bắt buộc</span></td>
                                        <td>Nền tảng mạng xã hội: <code>"facebook"</code> hoặc <code>"tiktok"</code></td>
                                    </tr>
                                    <tr>
                                        <td><code>x_social_profile_name</code></td>
                                        <td><code>string</code></td>
                                        <td><span class="badge bg-danger">Bắt buộc</span></td>
                                        <td>Tên hiển thị tài khoản mạng xã hội</td>
                                    </tr>
                                    <tr>
                                        <td><code>x_social_external_id</code></td>
                                        <td><code>string</code></td>
                                        <td><span class="badge bg-secondary">Khuyên dùng</span></td>
                                        <td>ID duy nhất từ MXH để chống trùng lặp (Idempotency)</td>
                                    </tr>
                                    <tr>
                                        <td><code>customer_name</code></td>
                                        <td><code>string</code></td>
                                        <td><span class="badge bg-light text-dark">Tùy chọn</span></td>
                                        <td>Tên khách hàng liên hệ (Mặc định lấy profile_name)</td>
                                    </tr>
                                    <tr>
                                        <td><code>email</code></td>
                                        <td><code>string</code></td>
                                        <td><span class="badge bg-light text-dark">Tùy chọn</span></td>
                                        <td>Email khách hàng (dùng để tìm/tạo res.partner)</td>
                                    </tr>
                                    <tr>
                                        <td><code>phone</code></td>
                                        <td><code>string</code></td>
                                        <td><span class="badge bg-light text-dark">Tùy chọn</span></td>
                                        <td>Số điện thoại liên hệ</td>
                                    </tr>
                                    <tr>
                                        <td><code>x_social_post_text</code></td>
                                        <td><code>string</code></td>
                                        <td><span class="badge bg-light text-dark">Tùy chọn</span></td>
                                        <td>Nội dung bình luận / tin nhắn / bài viết</td>
                                    </tr>
                                    <tr>
                                        <td><code>x_social_profile_url</code></td>
                                        <td><code>string</code></td>
                                        <td><span class="badge bg-light text-dark">Tùy chọn</span></td>
                                        <td>URL trang cá nhân</td>
                                    </tr>
                                    <tr>
                                        <td><code>x_social_post_url</code></td>
                                        <td><code>string</code></td>
                                        <td><span class="badge bg-light text-dark">Tùy chọn</span></td>
                                        <td>URL bài viết tương tác</td>
                                    </tr>
                                    <tr>
                                        <td><code>x_social_page_url</code></td>
                                        <td><code>string</code></td>
                                        <td><span class="badge bg-light text-dark">Tùy chọn</span></td>
                                        <td>URL fanpage / kênh sở hữu</td>
                                    </tr>
                                </tbody>
                            </table>
                        </div>

                        <h6 class="fw-bold mt-4">Quy tắc Xử lý Nghiệp vụ</h6>
                        <ul class="text-muted">
                            <li><strong>Xác thực:</strong> Header <code>X-API-Key</code> phải khớp với cấu hình hệ thống (<code>sgt_social_crm.api_key</code>).</li>
                            <li><strong>Chống trùng lặp (Idempotency):</strong> Khi gửi kèm <code>x_social_external_id</code>, hệ thống kiểm tra deal cũ. Nếu đã tồn tại thì cập nhật (<code>"action": "update"</code>), nếu chưa có thì tạo mới (<code>"action": "create"</code>).</li>
                            <li><strong>Khách hàng (Contact):</strong> Tự động tìm <code>res.partner</code> theo email hoặc phone. Nếu chưa có, tạo mới liên hệ.</li>
                            <li><strong>Nhật ký tương tác:</strong> Tự động ghi nhận log vào <code>sgt.social.log</code> liên kết với Deal tương ứng.</li>
                        </ul>
                    </div>
                </div>

                <!-- Code Examples Card -->
                <div class="card">
                    <div class="card-header">Ví dụ Mã nguồn Gọi API</div>
                    <div class="card-body">
                        <ul class="nav nav-tabs" id="codeTabs" role="tablist">
                            <li class="nav-item"><button class="nav-link active" data-bs-toggle="tab" data-bs-target="#curlTab" type="button">cURL</button></li>
                            <li class="nav-item"><button class="nav-link" data-bs-toggle="tab" data-bs-target="#psTab" type="button">PowerShell</button></li>
                            <li class="nav-item"><button class="nav-link" data-bs-toggle="tab" data-bs-target="#pyTab" type="button">Python</button></li>
                            <li class="nav-item"><button class="nav-link" data-bs-toggle="tab" data-bs-target="#jsTab" type="button">JavaScript Fetch</button></li>
                        </ul>
                        <div class="tab-content pt-3">
                            <div class="tab-pane fade show active" id="curlTab">
<pre><code>curl -X POST "http://localhost:8070/social_deal/create" \\
     -H "Content-Type: application/json" \\
     -H "X-API-Key: {configured_key}" \\
     -d '{{
       "x_social_platform": "facebook",
       "x_social_profile_name": "Nguyen Van A",
       "x_social_external_id": "FB-10001",
       "customer_name": "Nguyen Van A",
       "email": "nguyenvana@example.com",
       "phone": "0900000000",
       "x_social_post_text": "Toi muon hoi gia san pham",
       "x_social_profile_url": "https://facebook.com/nguyenvana"
     }}'</code></pre>
                            </div>
                            <div class="tab-pane fade" id="psTab">
<pre><code>$headers = @{{
    "X-API-Key" = "{configured_key}"
}}
$body = @{{
    x_social_platform     = "facebook"
    x_social_profile_name = "Nguyen Van A"
    x_social_external_id  = "FB-10001"
    customer_name         = "Nguyen Van A"
    email                 = "nguyenvana@example.com"
    phone                 = "0900000000"
    x_social_post_text    = "Toi muon hoi gia san pham"
}} | ConvertTo-Json

Invoke-RestMethod -Uri "http://localhost:8070/social_deal/create" `
    -Method POST -Headers $headers -ContentType "application/json" -Body $body</code></pre>
                            </div>
                            <div class="tab-pane fade" id="pyTab">
<pre><code>import requests

url = "http://localhost:8070/social_deal/create"
headers = {{
    "Content-Type": "application/json",
    "X-API-Key": "{configured_key}"
}}
payload = {{
    "x_social_platform": "facebook",
    "x_social_profile_name": "Nguyen Van A",
    "x_social_external_id": "FB-10001",
    "customer_name": "Nguyen Van A",
    "email": "nguyenvana@example.com",
    "phone": "0900000000",
    "x_social_post_text": "Toi muon hoi gia san pham"
}}

response = requests.post(url, json=payload, headers=headers)
print(response.json())</code></pre>
                            </div>
                            <div class="tab-pane fade" id="jsTab">
<pre><code>fetch("http://localhost:8070/social_deal/create", {{
    method: "POST",
    headers: {{
        "Content-Type": "application/json",
        "X-API-Key": "{configured_key}"
    }},
    body: JSON.stringify({{
        x_social_platform: "facebook",
        x_social_profile_name: "Nguyen Van A",
        x_social_external_id: "FB-10001",
        customer_name: "Nguyen Van A",
        email: "nguyenvana@example.com",
        phone: "0900000000",
        x_social_post_text: "Toi muon hoi gia san pham"
    }})
}})
.then(res => res.json())
.then(data => console.log(data));</code></pre>
                            </div>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Interactive Tester (Right Column) -->
            <div class="col-lg-4">
                <div class="card sticky-top" style="top: 1rem;">
                    <div class="card-header bg-primary text-white d-flex justify-content-between align-items-center">
                        <span>Trình Kiểm thử API Trực tiếp</span>
                        <span class="badge bg-light text-primary">Live</span>
                    </div>
                    <div class="card-body">
                        <div class="mb-3">
                            <label class="form-label small fw-bold">Header: X-API-Key</label>
                            <input type="text" id="apiKeyInput" class="form-control form-control-sm font-monospace" value="{configured_key}">
                        </div>

                        <div class="mb-3">
                            <div class="d-flex justify-content-between align-items-center mb-1">
                                <label class="form-label small fw-bold mb-0">Payload (JSON)</label>
                                <div class="btn-group btn-group-sm">
                                    <button class="btn btn-outline-secondary btn-sm py-0" onclick="setPreset('fb')">Facebook</button>
                                    <button class="btn btn-outline-secondary btn-sm py-0" onclick="setPreset('tt')">TikTok</button>
                                </div>
                            </div>
                            <textarea id="payloadInput" class="form-control form-control-sm font-monospace" rows="12"></textarea>
                        </div>

                        <button id="sendBtn" class="btn btn-success w-100" onclick="sendLiveRequest()">
                            Gửi Request (POST)
                        </button>

                        <div id="responseContainer" class="mt-3 d-none">
                            <div class="d-flex justify-content-between align-items-center mb-1">
                                <span class="small fw-bold">Response:</span>
                                <span id="statusBadge" class="badge"></span>
                            </div>
                            <pre id="responseBody" class="mb-0" style="max-height: 250px; overflow-y: auto;"></pre>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <script src="https://cdnjs.cloudflare.com/ajax/libs/bootstrap/5.3.2/js/bootstrap.bundle.min.js"></script>
    <script>
        const presets = {{
            fb: {{
                x_social_platform: "facebook",
                x_social_profile_name: "Nguyen Van A",
                x_social_profile_url: "https://facebook.com/nguyenvana",
                x_social_post_url: "https://facebook.com/posts/123",
                x_social_page_url: "https://facebook.com/congtyabc",
                x_social_post_text: "Toi muon hoi gia san pham A",
                x_social_external_id: "FB-" + Date.now(),
                customer_name: "Nguyen Van A",
                email: "nguyenvana@example.com",
                phone: "0900000000"
            }},
            tt: {{
                x_social_platform: "tiktok",
                x_social_profile_name: "Le Van C",
                x_social_profile_url: "https://tiktok.com/@levanc",
                x_social_post_url: "https://tiktok.com/@levanc/video/123",
                x_social_page_url: "https://tiktok.com/@levanc",
                x_social_post_text: "Yeu cau tu van san pham tren TikTok",
                x_social_external_id: "TT-" + Date.now(),
                customer_name: "Le Van C",
                email: "levanc@example.com",
                phone: "0988776655"
            }}
        }};

        function setPreset(type) {{
            document.getElementById('payloadInput').value = JSON.stringify(presets[type], null, 2);
        }}

        setPreset('fb');

        async function sendLiveRequest() {{
            const btn = document.getElementById('sendBtn');
            const apiKey = document.getElementById('apiKeyInput').value.trim();
            const payloadRaw = document.getElementById('payloadInput').value;
            const container = document.getElementById('responseContainer');
            const statusBadge = document.getElementById('statusBadge');
            const responseBody = document.getElementById('responseBody');

            btn.disabled = true;
            btn.innerText = "Đang gửi...";

            try {{
                const payload = JSON.parse(payloadRaw);
                const resp = await fetch("/social_deal/create", {{
                    method: "POST",
                    headers: {{
                        "Content-Type": "application/json",
                        "X-API-Key": apiKey
                    }},
                    body: JSON.stringify(payload)
                }});

                const data = await resp.json();
                container.classList.remove('d-none');
                statusBadge.innerText = resp.status + " " + resp.statusText;
                statusBadge.className = resp.ok ? "badge bg-success" : "badge bg-danger";
                responseBody.innerText = JSON.stringify(data, null, 2);
            }} catch (err) {{
                container.classList.remove('d-none');
                statusBadge.innerText = "Error";
                statusBadge.className = "badge bg-danger";
                responseBody.innerText = String(err);
            }} finally {{
                btn.disabled = false;
                btn.innerText = "Gửi Request (POST)";
            }}
        }}
    </script>
</body>
</html>"""
        return request.make_response(
            html,
            headers=[("Content-Type", "text/html; charset=utf-8")],
        )

    # =========================================================
    # CREATE / UPDATE SOCIAL DEAL
    # =========================================================

    @http.route(
        "/social_deal/create",
        type="http",
        auth="none",
        methods=["POST", "OPTIONS"],
        csrf=False,
        cors=None,
    )
    def create_social_deal(self, **kwargs):

        # =====================================================
        # CORS PREFLIGHT
        # =====================================================

        if request.httprequest.method == "OPTIONS":

            origin = self._get_request_origin()
            allowed_origins = self._get_allowed_origins()

            if origin and origin not in allowed_origins:
                return self._json_response(
                    {
                        "success": False,
                        "error": "CORS origin is not allowed.",
                    },
                    403,
                )

            return self._json_response(
                {
                    "success": True,
                    "message": "CORS preflight OK.",
                },
                200,
            )

        # =====================================================
        # CORS CHECK
        # =====================================================

        origin = self._get_request_origin()
        allowed_origins = self._get_allowed_origins()

        if origin and origin not in allowed_origins:
            return self._json_response(
                {
                    "success": False,
                    "error": "CORS origin is not allowed.",
                },
                403,
            )

        # =====================================================
        # API KEY CHECK
        # =====================================================

        auth_result = self._check_api_key()

        if not auth_result["valid"]:
            return self._json_response(
                {
                    "success": False,
                    "error": auth_result["error"],
                },
                auth_result["status"],
            )

        # =====================================================
        # ODOO USER CONTEXT
        # =====================================================
        #
        # auth="none" does not provide a normal res.users record.
        # crm.lead.create() -> mail.thread -> message_post()
        # requires a valid Odoo user.
        #
        # Use Administrator as the API execution user.
        #

        try:
            admin_user = request.env.ref(
                "base.user_admin"
            ).sudo()

            request.update_env(user=admin_user.id, su=True)
            api_env = request.env

        except Exception as error:

            _logger.exception(
                "Cannot initialize Odoo API user."
            )

            return self._json_response(
                {
                    "success": False,
                    "error": (
                        "Cannot initialize Odoo API user: "
                        + str(error)
                    ),
                },
                500,
            )

        # =====================================================
        # MAIN PROCESS
        # =====================================================

        try:

            # -------------------------------------------------
            # READ REQUEST BODY
            # -------------------------------------------------

            raw_data = request.httprequest.data

            if not raw_data:
                return self._json_response(
                    {
                        "success": False,
                        "error": "Request body is empty.",
                    },
                    400,
                )

            try:
                data = json.loads(
                    raw_data.decode("utf-8")
                )

            except Exception:

                return self._json_response(
                    {
                        "success": False,
                        "error": "Invalid JSON body.",
                    },
                    400,
                )

            # -------------------------------------------------
            # PLATFORM
            # -------------------------------------------------

            platform = str(
                data.get(
                    "x_social_platform",
                    "",
                )
            ).strip().lower()

            if platform not in [
                "facebook",
                "tiktok",
            ]:

                return self._json_response(
                    {
                        "success": False,
                        "error": (
                            "x_social_platform must be "
                            "'facebook' or 'tiktok'."
                        ),
                    },
                    400,
                )

            # -------------------------------------------------
            # PROFILE NAME
            # -------------------------------------------------

            profile_name = str(
                data.get(
                    "x_social_profile_name",
                    "",
                )
            ).strip()

            if not profile_name:

                return self._json_response(
                    {
                        "success": False,
                        "error": (
                            "x_social_profile_name "
                            "is required."
                        ),
                    },
                    400,
                )

            # -------------------------------------------------
            # SOCIAL DATA
            # -------------------------------------------------

            profile_url = data.get(
                "x_social_profile_url"
            )

            post_url = data.get(
                "x_social_post_url"
            )

            page_url = data.get(
                "x_social_page_url"
            )

            post_text = data.get(
                "x_social_post_text"
            )

            external_id = data.get(
                "x_social_external_id"
            )

            customer_name = (
                data.get("customer_name")
                or profile_name
            )

            email = data.get("email")
            phone = data.get("phone")

            # -------------------------------------------------
            # FIND / CREATE PARTNER
            # -------------------------------------------------

            partner = False

            if email:

                partner = api_env[
                    "res.partner"
                ].search(
                    [
                        (
                            "email",
                            "=",
                            email,
                        )
                    ],
                    limit=1,
                )

            if not partner and phone:

                partner = api_env[
                    "res.partner"
                ].search(
                    [
                        (
                            "phone",
                            "=",
                            phone,
                        )
                    ],
                    limit=1,
                )

            if not partner:

                partner = api_env[
                    "res.partner"
                ].create(
                    {
                        "name": customer_name,
                        "email": email,
                        "phone": phone,
                    }
                )

            # -------------------------------------------------
            # FIND EXISTING CRM DEAL
            # -------------------------------------------------

            lead = False

            if external_id:

                lead = api_env[
                    "crm.lead"
                ].search(
                    [
                        (
                            "x_social_external_id",
                            "=",
                            external_id,
                        ),
                        (
                            "x_social_platform",
                            "=",
                            platform,
                        ),
                    ],
                    limit=1,
                )

            # -------------------------------------------------
            # CRM DEAL VALUES
            # -------------------------------------------------

            vals = {
                "name": (
                    f"{customer_name} - "
                    f"{platform.capitalize()}"
                ),

                "partner_id": partner.id,

                "type": "opportunity",

                "x_social_platform": platform,

                "x_social_profile_name":
                    profile_name,

                "x_social_profile_url":
                    profile_url,

                "x_social_post_url":
                    post_url,

                "x_social_page_url":
                    page_url,

                "x_social_post_text":
                    post_text,

                "x_social_external_id":
                    external_id,

                "x_social_api_created":
                    True,

                "x_social_last_sync":
                    fields.Datetime.now(),
            }

            if email:
                vals["email_from"] = email

            if phone:
                vals["phone"] = phone

            # -------------------------------------------------
            # CREATE / UPDATE
            # -------------------------------------------------

            if lead:

                lead.write(vals)

                action = "update"

            else:

                lead = api_env[
                    "crm.lead"
                ].create(vals)

                action = "create"

            # -------------------------------------------------
            # SOCIAL CHANNEL
            # -------------------------------------------------

            channel_model = api_env[
                "sgt.social.channel"
            ]

            channel = channel_model.search(
                [
                    (
                        "code",
                        "=",
                        platform.upper(),
                    )
                ],
                limit=1,
            )

            if not channel:

                channel = channel_model.create(
                    {
                        "name":
                            platform.capitalize(),

                        "code":
                            platform.upper(),

                        "active":
                            True,
                    }
                )

            # -------------------------------------------------
            # SOCIAL LOG
            # -------------------------------------------------

            api_env[
                "sgt.social.log"
            ].create(
                {
                    "lead_id":
                        lead.id,

                    "social_channel_id":
                        channel.id,

                    "action":
                        action,

                    "message":
                        post_text,

                    "result":
                        "Social Deal processed successfully.",

                    "user_id":
                        admin_user.id,
                }
            )

            # Flush all pending changes to the database
            api_env.cr.flush()

            # -------------------------------------------------
            # SUCCESS RESPONSE
            # -------------------------------------------------

            return self._json_response(
                {
                    "success": True,

                    "message":
                        "Social Deal processed successfully.",

                    "action":
                        action,

                    "crm_lead_id":
                        lead.id,

                    "crm_lead_name":
                        lead.name,

                    "partner_id":
                        partner.id,

                    "social_platform":
                        platform,
                },
                200,
            )

        except Exception as error:

            _logger.exception(
                "Social Deal API error"
            )
            try:
                request.env.cr.rollback()
            except Exception:
                pass

            return self._json_response(
                {
                    "success": False,
                    "error": str(error),
                },
                500,
            )


