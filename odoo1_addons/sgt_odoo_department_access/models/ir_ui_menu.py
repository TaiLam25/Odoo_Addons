# -*- coding: utf-8 -*-
import logging
from odoo import models, api, tools

_logger = logging.getLogger(__name__)


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    @api.model_create_multi
    def create(self, vals_list):
        res = super().create(vals_list)
        if 'sgt.app.feature' in self.env and 'sgt.app.tab' in self.env:
            try:
                self.env['sgt.app.feature'].sudo().auto_sync_if_needed()
            except Exception as e:
                _logger.warning("Auto sync error on menu create: %s", e)
        return res

    def unlink(self):
        res = super().unlink()
        if 'sgt.app.feature' in self.env and 'sgt.app.tab' in self.env:
            try:
                self.env['sgt.app.feature'].sudo().auto_sync_if_needed()
            except Exception as e:
                _logger.warning("Auto sync error on menu unlink: %s", e)
        return res

    @api.model
    @tools.ormcache('self.env.uid', 'debug', 'self.env.lang')
    def load_menus(self, debug):
        """
        Phân quyền hiển thị Menu & Chức năng:
        - Thay vì hiển thị toàn bộ menu như Admin rồi hiện popup thông báo 'Bạn không có quyền',
          hệ thống TRỰC TIẾP ẨN các Chức năng lớn (Root Apps) và Tab nhỏ (Submenus) mà người dùng
          không được cấp quyền.
        - Admin / Superuser (uid 1, 2 hoặc group_system): hiển thị đầy đủ tất cả menu.
        - Người dùng nội bộ:
          + Settings và Apps luôn luôn bị ẩn (trừ Admin).
          + Nếu có cấu hình chức năng (allowed_feature_ids): chỉ hiển thị các App gốc được cấp
            (kèm tiện ích cơ bản như Discuss, Calendar). Các App khác trực tiếp ẩn hoàn toàn.
          + Nếu có cấu hình tab nhỏ (allowed_tab_ids): bên trong từng App được phép, chỉ hiển thị
            các Tab nhỏ được cấp (và các menu con của tab đó). Các tab khác trực tiếp ẩn hoàn toàn.
        """
        if 'sgt.app.feature' in self.env and 'sgt.app.tab' in self.env:
            try:
                self.env['sgt.app.feature'].sudo().auto_sync_if_needed()
            except Exception as e:
                _logger.warning("Auto sync error on load_menus: %s", e)

        user = self.env.user
        is_admin = user.id in (1, 2) or user.has_group('base.group_system')
        if is_admin:
            return super().load_menus(debug)

        # Lấy cây menu đầy đủ của hệ thống
        admin_user = self.env.ref('base.user_admin', raise_if_not_found=False)
        full_menus = super(IrUiMenu, self.with_user(admin_user or user)).load_menus(debug)
        if not full_menus or 'root' not in full_menus:
            return full_menus

        menu_dict = dict(full_menus)
        root = dict(menu_dict.get('root', {}))
        root_children = list(root.get('children', []))

        # 1. Tập hợp các Root Menu IDs được phép
        has_custom = bool(user.allowed_feature_ids or user.allowed_tab_ids)
        allowed_root_ids = set()
        if has_custom and user.allowed_feature_ids:
            allowed_root_ids.update(user.allowed_feature_ids.mapped('root_menu_id').ids)

        # Tiện ích cơ bản (Thảo luận / Lịch) luôn hiển thị nếu có
        basic_utility_xmlids = [
            'mail.menu_root_discuss',
            'calendar.mail_menu_calendar',
        ]
        for xmlid in basic_utility_xmlids:
            m = self.env.ref(xmlid, raise_if_not_found=False)
            if m:
                allowed_root_ids.add(m.id)

        # Cài đặt & Ứng dụng luôn bị ẩn với non-admin
        blocked_root_xmlids = [
            'base.menu_administration',
            'base.menu_management',
        ]
        blocked_root_ids = set()
        for xmlid in blocked_root_xmlids:
            m = self.env.ref(xmlid, raise_if_not_found=False)
            if m:
                blocked_root_ids.add(m.id)

        # 2. Tập hợp các Tab Menu IDs được phép (bao gồm tất cả menu con cấp dưới)
        allowed_tab_menu_ids = set()
        if has_custom and user.allowed_tab_ids:
            tab_menus = user.allowed_tab_ids.mapped('menu_id')
            if tab_menus:
                all_tab_menus = self.env['ir.ui.menu'].sudo().search([('id', 'child_of', tab_menus.ids)])
                allowed_tab_menu_ids = set(all_tab_menus.ids)

        # 3. Lọc danh sách Root Apps (Ẩn hoàn toàn các App không được phép)
        filtered_root_children = []
        for r_id in root_children:
            if r_id in blocked_root_ids:
                continue
            r_menu = menu_dict.get(r_id)
            if not r_menu:
                continue
            r_xmlid = (r_menu.get('xmlid') or '').lower()
            r_name = (r_menu.get('name') or '').lower()
            if r_xmlid in ('base.menu_administration', 'base.menu_management') or r_name in ('settings', 'apps', 'cài đặt', 'ứng dụng'):
                continue

            if has_custom and allowed_root_ids:
                if r_id not in allowed_root_ids:
                    if r_name not in ('discuss', 'calendar', 'thảo luận', 'lịch'):
                        continue

            filtered_root_children.append(r_id)

        root['children'] = filtered_root_children
        menu_dict['root'] = root

        # 4. Lọc các Tab nhỏ bên trong từng Root App (Ẩn hoàn toàn các Tab không được phép)
        if has_custom and allowed_tab_menu_ids:
            for r_id in filtered_root_children:
                r_menu = dict(menu_dict.get(r_id, {}))
                children = list(r_menu.get('children', []))
                if children:
                    filtered_children = [c_id for c_id in children if c_id in allowed_tab_menu_ids]
                    r_menu['children'] = filtered_children
                    menu_dict[r_id] = r_menu

                    # Lọc tiếp tầng con bên dưới nếu có
                    for c_id in filtered_children:
                        c_menu = dict(menu_dict.get(c_id, {}))
                        sub_children = list(c_menu.get('children', []))
                        if sub_children:
                            c_menu['children'] = [s_id for s_id in sub_children if s_id in allowed_tab_menu_ids]
                            menu_dict[c_id] = c_menu

        # 5. Dọn dẹp: chỉ giữ lại root và các menu có thể tiếp cận từ root['children']
        reachable = set()
        def collect_reachable(m_id):
            reachable.add(m_id)
            m = menu_dict.get(m_id)
            if m and m.get('children'):
                for c in m['children']:
                    collect_reachable(c)

        for r in filtered_root_children:
            collect_reachable(r)

        return {k: v for k, v in menu_dict.items() if k == 'root' or k in reachable}
