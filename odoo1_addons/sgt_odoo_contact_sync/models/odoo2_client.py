import logging
import socket
import xmlrpc.client
from urllib.parse import urlparse

_logger = logging.getLogger(__name__)


def sanitize_for_xmlrpc(data):
    """Recursively convert Markupsafe / special string objects to standard str for XML-RPC."""
    if isinstance(data, dict):
        return {k: sanitize_for_xmlrpc(v) for k, v in data.items()}
    elif isinstance(data, (list, tuple)):
        return [sanitize_for_xmlrpc(item) for item in data]
    elif hasattr(data, '__html__') or type(data).__name__ == 'Markup':
        return str(data)
    return data


class Odoo2ClientError(Exception):
    """Base exception for Odoo2 XML-RPC client errors."""
    pass


class Odoo2ConnectionError(Odoo2ClientError):
    """Raised when connection to Odoo2 fails."""
    pass


class Odoo2AuthError(Odoo2ClientError):
    """Raised when authentication on Odoo2 fails."""
    pass


class Odoo2ValidationError(Odoo2ClientError):
    """Raised when mapping or data validation fails."""
    pass


class Odoo2Client:
    """Service to communicate with remote Odoo 2 via XML-RPC."""

    def __init__(self, url, database, username, password, timeout=15):
        self.url = (url or '').strip().rstrip('/')
        self.database = (database or '').strip()
        self.username = (username or '').strip()
        self.password = password or ''
        self.timeout = int(timeout) if timeout else 15
        self.uid = None
        self._common = None
        self._models = None

    def _sanitize_url(self):
        if not self.url:
            raise Odoo2ConnectionError("URL Odoo 2 không được để trống.")
        parsed = urlparse(self.url)
        if not parsed.scheme or not parsed.netloc:
            raise Odoo2ConnectionError(f"URL Odoo 2 không hợp lệ: '{self.url}'. Cần có định dạng http://host:port hoặc https://domain")
        return self.url

    def connect(self):
        """Connect to Odoo 2 XML-RPC endpoints."""
        url = self._sanitize_url()
        common_url = f"{url}/xmlrpc/2/common"
        object_url = f"{url}/xmlrpc/2/object"

        _logger.info("[ODOO2] Connecting to %s (timeout: %ss)...", url, self.timeout)

        # Set default timeout for socket operations
        socket.setdefaulttimeout(self.timeout)

        try:
            self._common = xmlrpc.client.ServerProxy(common_url, allow_none=True)
            self._models = xmlrpc.client.ServerProxy(object_url, allow_none=True)
        except Exception as err:
            _logger.error("[ODOO2] Connection failed: %s", err)
            raise Odoo2ConnectionError(f"Không thể kết nối đến máy chủ Odoo 2 tại '{url}': {err}")

        return True

    def authenticate(self):
        """Authenticate on Odoo 2 and obtain UID."""
        if not self._common:
            self.connect()

        if not self.database:
            raise Odoo2AuthError("Tên Database Odoo 2 không được để trống.")
        if not self.username:
            raise Odoo2AuthError("Username Odoo 2 không được để trống.")

        _logger.info("[ODOO2] Authenticating user '%s' on database '%s'...", self.username, self.database)

        try:
            self.uid = self._common.authenticate(
                self.database,
                self.username,
                self.password,
                {}
            )
        except (socket.timeout, TimeoutError) as err:
            _logger.error("[ODOO2] Authentication timeout: %s", err)
            raise Odoo2ConnectionError(f"Kết nối Odoo 2 bị quá thời gian (timeout {self.timeout}s). Vui lòng kiểm tra địa chỉ máy chủ.")
        except ConnectionRefusedError as err:
            _logger.error("[ODOO2] Connection refused: %s", err)
            raise Odoo2ConnectionError(f"Máy chủ Odoo 2 từ chối kết nối tại '{self.url}'. Kiểm tra xem Odoo 2 có đang chạy không.")
        except OSError as err:
            _logger.error("[ODOO2] Network error: %s", err)
            raise Odoo2ConnectionError(f"Lỗi mạng khi kết nối Odoo 2: {err}")
        except xmlrpc.client.ProtocolError as err:
            _logger.error("[ODOO2] Protocol error: %s", err)
            raise Odoo2ConnectionError(f"Lỗi giao thức XML-RPC Odoo 2 (HTTP code {err.errcode}): {err.errmsg}")
        except Exception as err:
            _logger.error("[ODOO2] Authentication error: %s", err)
            raise Odoo2AuthError(f"Lỗi xác thực Odoo 2: {err}")

        if not self.uid:
            _logger.warning("[ODOO2] Authentication failed for user '%s' on DB '%s'", self.username, self.database)
            raise Odoo2AuthError(
                f"Đăng nhập Odoo 2 thất bại: Sai username, password hoặc database ('{self.database}')."
            )

        _logger.info("[ODOO2] Authentication successful (UID: %s)", self.uid)
        return self.uid

    def ensure_authenticated(self):
        """Ensure client is connected and authenticated."""
        if not self.uid or not self._models:
            self.authenticate()
        return self.uid

    def execute_kw(self, model, method, args, kwargs=None):
        """Execute a method on remote Odoo 2 model."""
        self.ensure_authenticated()
        if kwargs is None:
            kwargs = {}

        # Sanitize data for XML-RPC to avoid cannot marshal <class 'markupsafe.Markup'>
        clean_args = sanitize_for_xmlrpc(args)
        clean_kwargs = sanitize_for_xmlrpc(kwargs)

        try:
            return self._models.execute_kw(
                self.database,
                self.uid,
                self.password,
                model,
                method,
                clean_args,
                clean_kwargs
            )
        except xmlrpc.client.Fault as err:
            _logger.error("[ODOO2] XML-RPC Fault calling %s.%s: %s", model, method, err.faultString)
            raise Odoo2ClientError(f"Lỗi máy chủ Odoo 2 ({model}.{method}): {err.faultString}")
        except (socket.timeout, TimeoutError) as err:
            _logger.error("[ODOO2] Timeout calling %s.%s: %s", model, method, err)
            raise Odoo2ConnectionError(f"Quá thời gian kết nối (timeout {self.timeout}s) khi gọi Odoo 2 ({model}.{method}).")
        except Exception as err:
            _logger.error("[ODOO2] Error calling %s.%s: %s", model, method, err)
            raise Odoo2ClientError(f"Lỗi XML-RPC ({model}.{method}): {err}")

    def fields_get(self, model, attributes=None):
        """Get fields metadata for remote model."""
        _logger.info("[ODOO2] Getting fields for model '%s'...", model)
        kwargs = {}
        if attributes:
            kwargs['attributes'] = attributes
        return self.execute_kw(model, 'fields_get', [], kwargs)

    def search(self, model, domain, offset=0, limit=None, order=None):
        """Search IDs for remote model."""
        kwargs = {'offset': offset}
        if limit is not None:
            kwargs['limit'] = limit
        if order is not None:
            kwargs['order'] = order
        return self.execute_kw(model, 'search', [domain], kwargs)

    def read(self, model, ids, fields=None):
        """Read records for remote model."""
        kwargs = {}
        if fields:
            kwargs['fields'] = fields
        return self.execute_kw(model, 'read', [ids], kwargs)

    def create(self, model, values):
        """Create record on remote model."""
        return self.execute_kw(model, 'create', [values])

    def write(self, model, ids, values):
        """Write values to records on remote model."""
        return self.execute_kw(model, 'write', [ids, values])

    # -------------------------------------------------------------------------
    # Partner Specific Operations
    # -------------------------------------------------------------------------

    def search_partner(self, domain, limit=1):
        """Search partner on remote Odoo 2."""
        return self.search('res.partner', domain, limit=limit)

    def find_partner_by_email(self, email):
        """Find remote partner by email."""
        if not email or not str(email).strip():
            return None
        email_clean = str(email).strip()
        ids = self.search_partner([['email', '=', email_clean]], limit=1)
        if not ids:
            # Fallback case-insensitive
            ids = self.search_partner([['email', '=ilike', email_clean]], limit=1)
        return ids[0] if ids else None

    def find_partner_by_phone(self, phone):
        """Find remote partner by phone (Task 6: tìm Contact theo phone)."""
        if not phone or not str(phone).strip():
            return None
        phone_clean = str(phone).strip()
        # In base Odoo 19 res.partner, 'phone' is standard while 'mobile' might not exist.
        # Query phone first, fallback to ilike.
        try:
            ids = self.search_partner([['phone', '=', phone_clean]], limit=1)
            if not ids:
                ids = self.search_partner([['phone', '=ilike', phone_clean]], limit=1)
            return ids[0] if ids else None
        except Exception as err:
            _logger.warning("[ODOO2] Search partner by phone '%s' error: %s", phone_clean, err)
            return None

    def find_partner(self, email=None, phone=None):
        """
        Duplicate matching priority (Task 6):
        1. Mobile / Phone (Task 6 mandatory requirement: tìm Contact theo phone)
        2. Email
        Returns partner_id if found, else None.
        """
        # 1. Match by Phone/Mobile first (Task 6)
        if phone and str(phone).strip():
            partner_id = self.find_partner_by_phone(phone)
            if partner_id:
                _logger.info("[SYNC] Found matching partner on Odoo 2 by Phone '%s' -> ID %s", phone, partner_id)
                return partner_id

        # 2. Match by Email
        if email and str(email).strip():
            partner_id = self.find_partner_by_email(email)
            if partner_id:
                _logger.info("[SYNC] Found matching partner on Odoo 2 by Email '%s' -> ID %s", email, partner_id)
                return partner_id

        return None

    def create_partner(self, values):
        """Create new partner on Odoo 2."""
        partner_id = self.create('res.partner', values)
        _logger.info("[SYNC] Created new partner on Odoo 2 -> ID %s", partner_id)
        return partner_id

    def update_partner(self, partner_id, values):
        """Update existing partner on Odoo 2."""
        self.write('res.partner', [partner_id], values)
        _logger.info("[SYNC] Updated existing partner on Odoo 2 -> ID %s", partner_id)
        return partner_id

    def sync_partner(self, values, email=None, phone=None):
        """
        Sync partner: Search by Email, then Phone.
        If found -> Update. If not found -> Create.
        Returns: (partner_id, action_taken) where action_taken is 'created' or 'updated'.
        """
        existing_id = self.find_partner(email=email, phone=phone)
        if existing_id:
            self.update_partner(existing_id, values)
            return existing_id, 'updated'
        else:
            new_id = self.create_partner(values)
            return new_id, 'created'

    # -------------------------------------------------------------------------
    # Relation Resolution Helpers
    # -------------------------------------------------------------------------

    def resolve_country_id(self, country_code):
        """Resolve remote country ID by country code (e.g. 'VN', 'US')."""
        if not country_code:
            return False
        ids = self.search('res.country', [['code', '=ilike', str(country_code).strip()]], limit=1)
        return ids[0] if ids else False

    def resolve_state_id(self, state_code, country_code=None):
        """Resolve remote state ID by state code and optional country code."""
        if not state_code:
            return False
        domain = [['code', '=ilike', str(state_code).strip()]]
        if country_code:
            country_id = self.resolve_country_id(country_code)
            if country_id:
                domain.append(['country_id', '=', country_id])
        ids = self.search('res.country.state', domain, limit=1)
        return ids[0] if ids else False

    def resolve_salesperson_id(self, login, email=None):
        """Resolve remote salesperson user ID by login or email."""
        if login:
            ids = self.search('res.users', [['login', '=', str(login).strip()]], limit=1)
            if ids:
                return ids[0]
        if email:
            ids = self.search('res.users', [['email', '=ilike', str(email).strip()]], limit=1)
            if ids:
                return ids[0]
        return False

    # -------------------------------------------------------------------------
    # Custom Field Auto-Creation Helper (Task 7 Advanced Requirement)
    # -------------------------------------------------------------------------

    def ensure_remote_custom_field(self, field_name, ttype='char', label=None, model='res.partner', **kwargs):
        """
        Task 7 Advanced: Tự tạo custom field remote nếu thiếu.
        Creates a custom field on remote Odoo 2 via XML-RPC ir.model.fields.
        """
        if not field_name.startswith('x_'):
            return False

        ttype = kwargs.get('field_type', ttype) or 'char'
        label = kwargs.get('field_label', label) or field_name

        model_ids = self.search('ir.model', [['model', '=', model]])
        if not model_ids:
            _logger.error("[ODOO2] Cannot find model '%s' to create custom field '%s'", model, field_name)
            return False

        # Check if already exists
        field_ids = self.search('ir.model.fields', [
            ['model', '=', model],
            ['name', '=', field_name],
        ])
        if field_ids:
            return field_ids[0]

        _logger.info("[ODOO2] Auto-creating missing custom field '%s' on remote model '%s'...", field_name, model)
        try:
            new_id = self.create('ir.model.fields', {
                'name': field_name,
                'field_description': label or field_name,
                'model_id': model_ids[0],
                'ttype': ttype or 'char',
                'state': 'manual',
            })
            _logger.info("[ODOO2] Successfully created custom field '%s' (ID %s) on Odoo 2", field_name, new_id)
            return new_id
        except Exception as exc:
            _logger.warning("[ODOO2] Failed to auto-create custom field '%s' on Odoo 2: %s", field_name, exc)
            return False

    def ensure_missing_custom_fields(self, missing_target_fields, model='res.partner'):
        """
        Iterate through missing fields on Odoo 2 and auto-create custom fields.
        Returns list of successfully created field names.
        """
        created = []
        for item in missing_target_fields:
            t_field = item.get('field') if isinstance(item, dict) else item
            b_name = item.get('business_name') if isinstance(item, dict) else t_field
            ttype = item.get('type', 'char') if isinstance(item, dict) else 'char'
            if t_field and t_field.startswith('x_'):
                if self.ensure_remote_custom_field(t_field, ttype=ttype, label=b_name, model=model):
                    created.append(t_field)
        return created

    # -------------------------------------------------------------------------
    # Mapping Validation Helper
    # -------------------------------------------------------------------------

    @staticmethod
    def validate_mapping(source_fields_meta, target_fields_meta, mapping_rules):
        """
        Validate mapping rules between source model and target model.
        Task 7 Requirements:
        - Map đúng kiểu dữ liệu (data type compatibility)
        - Field thiếu phải phát hiện (missing_fields)
        - Không làm hỏng sync nếu field optional không có (optional missing fields do not block sync)
        Returns: (is_valid, valid_mappings, errors, missing_fields)
        """
        valid_mappings = []
        errors = []
        missing_fields = []

        compatible_types = {
            'char': ['char', 'text', 'html'],
            'text': ['text', 'char', 'html'],
            'html': ['html', 'text'],
            'integer': ['integer', 'float'],
            'float': ['float'],
            'boolean': ['boolean'],
            'date': ['date'],
            'datetime': ['datetime'],
            'many2one': ['many2one'],
            'many2many': ['many2many'],
            'selection': ['selection', 'char'],
        }

        for rule in mapping_rules:
            b_name = rule.get('name')
            s_field = rule.get('source_field')
            t_field = rule.get('target_field')
            is_required = rule.get('required', False)
            f_type = rule.get('type', 'char')

            # Check source field on Odoo 1
            if s_field and s_field not in source_fields_meta:
                missing_fields.append({
                    'field': s_field,
                    'model': 'Odoo 1',
                    'business_name': b_name,
                    'type': f_type,
                    'required': is_required,
                })
                if is_required:
                    errors.append(f"Required source field '{s_field}' ({b_name}) không tồn tại trên Odoo 1.")
                continue

            # Check target field on Odoo 2
            if t_field and t_field not in target_fields_meta:
                missing_fields.append({
                    'field': t_field,
                    'model': 'Odoo 2',
                    'business_name': b_name,
                    'type': f_type,
                    'required': is_required,
                })
                if is_required:
                    errors.append(f"Required target field '{t_field}' ({b_name}) không tồn tại trên Odoo 2.")
                continue

            # If both fields exist, check type compatibility
            if s_field and t_field:
                s_meta = source_fields_meta[s_field]
                t_meta = target_fields_meta[t_field]
                s_type = s_meta.get('type')
                t_type = t_meta.get('type')

                allowed_types = compatible_types.get(s_type, [s_type])
                if t_type not in allowed_types and not rule.get('type_converter'):
                    err = f"Type mismatch cho '{b_name}': Odoo 1 ({s_field}: {s_type}) -> Odoo 2 ({t_field}: {t_type}) không tương thích."
                    errors.append(err)
                    continue

            valid_mappings.append(rule)

        is_valid = len(errors) == 0
        return is_valid, valid_mappings, errors, missing_fields
