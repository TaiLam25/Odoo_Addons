# -*- coding: utf-8 -*-
import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class SgtAppFeature(models.Model):
    _name = 'sgt.app.feature'
    _description = 'Chức năng hệ thống (Feature)'
    _order = 'sequence, name'

    name = fields.Char(string='Tên Chức năng', required=True)
    code = fields.Char(string='Mã Chức năng', required=True, index=True)
    root_menu_id = fields.Many2one('ir.ui.menu', string='Menu gốc (App Menu)', ondelete='set null')
    icon = fields.Char(string='Biểu tượng (Icon)', default='fa-cubes')
    sequence = fields.Integer(string='Thứ tự', default=10)
    color = fields.Integer(string='Màu sắc', default=0)
    active = fields.Boolean(string='Kích hoạt', default=True)
    description = fields.Text(string='Mô tả chức năng')

    tab_ids = fields.One2many('sgt.app.tab', 'feature_id', string='Danh sách Tab nhỏ')
    tab_count = fields.Integer(string='Số lượng Tab nhỏ', compute='_compute_tab_count')

    @api.constrains('code')
    def _check_code_unique(self):
        for rec in self:
            if rec.code and self.search_count([('code', '=', rec.code), ('id', '!=', rec.id)]) > 0:
                raise UserError('Mã chức năng phải là duy nhất trong hệ thống!')

    @api.depends('tab_ids')
    def _compute_tab_count(self):
        for rec in self:
            rec.tab_count = len(rec.tab_ids)

    @api.model
    def search_read(self, domain=None, fields=None, offset=0, limit=None, order=None):
        self.auto_sync_if_needed()
        return super().search_read(domain=domain, fields=fields, offset=offset, limit=limit, order=order)

    @api.model
    def auto_sync_if_needed(self):
        """
        Tự động kiểm tra và đồng bộ các Chức năng (Root Apps) và Tab nhỏ (Submenus)
        mỗi khi hệ thống có menu mới hoặc khi web reload.
        Đồng thời tự động cấp quyền truy cập các Tab mới cho những User / Mẫu chức vụ
        đã có quyền ở Chức năng cha để người dùng có thể thao tác ngay lập tức.
        """
        Menu = self.env['ir.ui.menu'].sudo()
        Feature = self.env['sgt.app.feature'].sudo()
        Tab = self.env['sgt.app.tab'].sudo()

        IGNORE_APPS = ['Tests', 'Link Tracker', 'Dashboards']

        # 1. Tìm các Root Menu chưa được đồng bộ
        root_menus = Menu.search([('parent_id', '=', False)], order='sequence, id')
        valid_roots = root_menus.filtered(lambda m: m.name not in IGNORE_APPS)
        synced_root_ids = set(Feature.search([('root_menu_id', '!=', False)]).mapped('root_menu_id').ids)
        missing_roots = valid_roots.filtered(lambda m: m.id not in synced_root_ids)

        # 2. Tìm các Tab Menu cấp 1 chưa được đồng bộ
        child_menus = Menu.search([('parent_id', 'in', valid_roots.ids)], order='sequence, id')
        synced_tab_menu_ids = set(Tab.search([('menu_id', '!=', False)]).mapped('menu_id').ids)
        missing_tabs = child_menus.filtered(lambda c: c.id not in synced_tab_menu_ids)

        # 3. Dọn dẹp orphan tabs (các tab mà menu đã bị xóa hoặc không hoạt động)
        orphan_tabs = Tab.search(['|', ('menu_id', '=', False), ('menu_id.active', '=', False)])

        # 4. Tìm các Chức năng lớn mà root menu đã bị xóa, bị ẩn hoặc nằm trong danh sách bỏ qua
        obsolete_features = Feature.search([('root_menu_id', '!=', False)]).filtered(
            lambda f: not f.root_menu_id.exists() or not f.root_menu_id.active or f.root_menu_id.name in IGNORE_APPS
        )

        if not missing_roots and not missing_tabs and not orphan_tabs and not obsolete_features:
            return False

        # Có thay đổi -> Thực hiện quét đồng bộ và tự động gán quyền
        return self._do_sync_and_auto_assign()

    @api.model
    def action_sync_system_features_and_tabs(self):
        """
        Nút bấm thủ công cho Admin: Đồng bộ Chức năng và Tab từ hệ thống Odoo.
        """
        sync_result = self._do_sync_and_auto_assign()
        created_f_count = len(sync_result.get('created_features', []))
        created_t_count = len(sync_result.get('new_tabs', []))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Đồng bộ thành công!'),
                'message': _('Đã quét và cập nhật %(f)d Chức năng mới, %(t)d Tab mới từ hệ thống.') % {
                    'f': created_f_count,
                    't': created_t_count,
                },
                'type': 'success',
                'sticky': False,
            }
        }

    @api.model
    def _do_sync_and_auto_assign(self):
        """
        Thực hiện đồng bộ toàn diện:
        - Quét Root Menus -> Tạo/cập nhật Chức năng lớn (Features)
        - Quét Child Menus -> Tạo/cập nhật Tab nhỏ (Tabs)
        - Dọn dẹp các Tab mà menu_id đã bị xóa khỏi hệ thống
        - Tự động gán các Tab mới cho User và Job Role Template đã có quyền ở Chức năng cha
        """
        APP_CODE_MAP = {
            'CRM': 'CRM',
            'HRM': 'HRM',
            'Employees': 'EMPLOYEES',
            'Contacts': 'CONTACTS',
            'Calendar': 'CALENDAR',
            'Discuss': 'DISCUSS',
            'Website': 'WEBSITE',
            'Events': 'EVENTS',
            'Match Making': 'MATCH_MAKING',
            'Apps': 'APPS',
            'Settings': 'SETTINGS',
        }
        IGNORE_APPS = ['Tests', 'Link Tracker', 'Dashboards']
        Menu = self.env['ir.ui.menu'].sudo()
        Feature = self.env['sgt.app.feature'].sudo()
        Tab = self.env['sgt.app.tab'].sudo()
        User = self.env['res.users'].sudo()
        Template = self.env['sgt.job.role.template'].sudo()

        # Dọn dẹp orphan tabs
        orphan_tabs = Tab.search(['|', ('menu_id', '=', False), ('menu_id.active', '=', False)])
        if orphan_tabs:
            orphan_tabs.unlink()

        # Dọn dẹp feature không hợp lệ hoặc menu gốc đã bị ẩn
        inactive_features = Feature.search([('root_menu_id', '!=', False)]).filtered(
            lambda f: not f.root_menu_id.exists() or not f.root_menu_id.active or f.root_menu_id.name in IGNORE_APPS
        )
        if inactive_features:
            inactive_features.unlink()

        root_menus = Menu.search([('parent_id', '=', False)], order='sequence, id')
        created_features = []
        new_tabs = []

        for r_menu in root_menus:
            if r_menu.name in IGNORE_APPS:
                continue

            code = APP_CODE_MAP.get(r_menu.name, r_menu.name.upper().replace(' ', '_'))
            feature = Feature.search([('code', '=', code)], limit=1)
            if not feature:
                feature = Feature.create({
                    'name': r_menu.name,
                    'code': code,
                    'root_menu_id': r_menu.id,
                    'sequence': r_menu.sequence or 10,
                    'description': f'Chức năng ứng dụng {r_menu.name}',
                })
                created_features.append(feature)
            else:
                if feature.name != r_menu.name or feature.root_menu_id != r_menu:
                    feature.write({
                        'name': r_menu.name,
                        'root_menu_id': r_menu.id,
                    })

            child_menus = Menu.search([('parent_id', '=', r_menu.id)], order='sequence, id')
            for c_menu in child_menus:
                tab, is_created = self._create_or_update_tab_record(feature, c_menu, c_menu.name)
                if is_created:
                    new_tabs.append(tab)

        # TỰ ĐỘNG CẬP NHẬT PHÂN QUYỀN:
        # Nếu có Tab mới được tạo dưới Chức năng cha:
        # Tự động cấp quyền truy cập Tab này cho các User và Job Role Template đã được cấp Chức năng cha
        if new_tabs:
            for tab in new_tabs:
                parent_feature = tab.feature_id
                # 1. Cập nhật cho User có chức năng cha
                users_with_feature = User.search([
                    ('allowed_feature_ids', 'in', [parent_feature.id])
                ])
                for u in users_with_feature:
                    if tab.id not in u.allowed_tab_ids.ids:
                        u.write({'allowed_tab_ids': [(4, tab.id)]})

                # 2. Cập nhật cho Mẫu chức vụ có chức năng cha
                templates_with_feature = Template.search([
                    ('allowed_feature_ids', 'in', [parent_feature.id])
                ])
                for tmpl in templates_with_feature:
                    if tab.id not in tmpl.allowed_tab_ids.ids:
                        tmpl.write({'allowed_tab_ids': [(4, tab.id)]})

            _logger.info(
                "SGT Department Access: Tự động phát hiện và đồng bộ %d Tab mới (%s). Đã tự động cập nhật phân quyền cho người dùng.",
                len(new_tabs), ", ".join(t.name for t in new_tabs)
            )

        # Xóa cache menu để giao diện web reload ngay lập tức
        if hasattr(self.env.registry, 'clear_cache'):
            self.env.registry.clear_cache()

        return {
            'created_features': created_features,
            'new_tabs': new_tabs,
        }

    @api.model
    def _create_or_update_tab_record(self, feature, menu, display_name):
        Tab = self.env['sgt.app.tab']
        code = f"{feature.code}_{menu.id}"
        action = menu.action
        model_name = False

        if not action:
            first_child = self.env['ir.ui.menu'].search([
                ('parent_id', 'child_of', menu.id),
                ('action', '!=', False)
            ], limit=1)
            if first_child:
                action = first_child.action

        if action:
            model_name = getattr(action, 'res_model', False)

        tab = Tab.search([('code', '=', code)], limit=1)
        if not tab:
            tab = Tab.search([('feature_id', '=', feature.id), ('menu_id', '=', menu.id)], limit=1)

        values = {
            'name': display_name,
            'code': code,
            'feature_id': feature.id,
            'menu_id': menu.id,
            'action_id': action.id if action else False,
            'model_name': model_name or '',
            'sequence': menu.sequence or 10,
        }

        if tab:
            changed = {}
            for k, v in values.items():
                curr_val = getattr(tab, k)
                if hasattr(curr_val, 'id'):
                    curr_val = curr_val.id
                if curr_val != v:
                    changed[k] = v
            if changed:
                tab.write(changed)
            return tab, False
        else:
            new_tab = Tab.create(values)
            return new_tab, True

    @api.model
    def _create_or_update_tab(self, feature, menu, display_name):
        """Hàm tương thích ngược"""
        tab, _ = self._create_or_update_tab_record(feature, menu, display_name)
        return tab


class SgtAppTab(models.Model):
    _name = 'sgt.app.tab'
    _description = 'Tab nhỏ (Sub-feature Tab)'
    _order = 'feature_id, sequence, name'

    name = fields.Char(string='Tên Tab nhỏ', required=True)
    code = fields.Char(string='Mã Tab', required=True, index=True)
    feature_id = fields.Many2one('sgt.app.feature', string='Thuộc Chức năng', required=True, ondelete='cascade', index=True)
    feature_code = fields.Char(related='feature_id.code', string='Mã Chức năng', store=True)

    menu_id = fields.Many2one('ir.ui.menu', string='Menu liên kết', ondelete='cascade')
    action_id = fields.Many2one('ir.actions.actions', string='Action liên kết', ondelete='set null')
    model_name = fields.Char(string='Mô hình dữ liệu (Model)')
    sequence = fields.Integer(string='Thứ tự', default=10)
    active = fields.Boolean(string='Kích hoạt', default=True)

    @api.model
    def search_read(self, domain=None, fields=None, offset=0, limit=None, order=None):
        self.env['sgt.app.feature'].auto_sync_if_needed()
        return super().search_read(domain=domain, fields=fields, offset=offset, limit=limit, order=order)

    @api.constrains('code')
    def _check_code_unique(self):
        for rec in self:
            if rec.code and self.search_count([('code', '=', rec.code), ('id', '!=', rec.id)]) > 0:
                raise UserError('Mã Tab phải là duy nhất!')


class SgtJobRoleTemplate(models.Model):
    _name = 'sgt.job.role.template'
    _description = 'Mẫu phân quyền theo Chức vụ (Job Role Template)'
    _order = 'department_id, name'

    name = fields.Char(string='Tên Mẫu Phân quyền', required=True)
    department_id = fields.Many2one('hr.department', string='Phòng ban', required=True)
    job_id = fields.Many2one('hr.job', string='Chức vụ / Vị trí công việc')
    description = fields.Text(string='Mô tả vai trò & trách nhiệm')

    allowed_feature_ids = fields.Many2many(
        'sgt.app.feature',
        'sgt_role_template_feature_rel',
        'template_id',
        'feature_id',
        string='Chức năng được phép truy cập'
    )
    allowed_tab_ids = fields.Many2many(
        'sgt.app.tab',
        'sgt_role_template_tab_rel',
        'template_id',
        'tab_id',
        string='Các Tab nhỏ được phép truy cập'
    )

    @api.onchange('allowed_feature_ids')
    def _onchange_allowed_feature_ids(self):
        """Khi chọn chức năng, tự động gợi ý chọn tất cả tab của chức năng đó"""
        if self.allowed_feature_ids:
            all_tabs = self.env['sgt.app.tab'].search([('feature_id', 'in', self.allowed_feature_ids.ids)])
            self.allowed_tab_ids = all_tabs
        else:
            self.allowed_tab_ids = False
