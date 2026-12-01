/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { menuService } from "@web/webclient/menus/menu_service";
import { actionService } from "@web/webclient/actions/action_service";
import { session } from "@web/session";
import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";

/**
 * Xử lý khi người dùng không có quyền:
 * Thay vì hiện popup/modal thông báo 'Bạn không có quyền', hệ thống trực tiếp ẩn chức năng
 * và ngăn chặn thao tác an toàn mà không làm gián đoạn người dùng bằng các dialog phiền phức.
 */
function showAccessDenied(env, title, message) {
    // Không mở AlertDialog hay window.alert gây phiền toái cho người dùng
    return;
}

/**
 * Tìm action đầu tiên của một cây menu mà người dùng ĐƯỢC PHÉP truy cập
 */
function findFirstAllowedActionId(menuSvc, menu, allowedActionIds, allowedMenuIds) {
    if (!menu) {
        return false;
    }
    // Nếu menu có action và nằm trong danh sách được phép
    if (menu.actionID) {
        if (!allowedActionIds || allowedActionIds.length === 0 || allowedActionIds.includes(menu.actionID) || (allowedMenuIds && allowedMenuIds.includes(menu.id))) {
            return menu.actionID;
        }
    }
    // Duyệt đệ quy qua các con
    if (menu.children && menu.children.length) {
        for (const childId of menu.children) {
            const child = menuSvc.getMenu(childId);
            if (child) {
                const actionId = findFirstAllowedActionId(menuSvc, child, allowedActionIds, allowedMenuIds);
                if (actionId) {
                    return actionId;
                }
            }
        }
    }
    return false;
}

/**
 * Kiểm tra phân quyền truy cập Chức năng lớn & Tab nhỏ
 * @returns {null | string} Trả về thông báo lỗi nếu bị chặn, ngược lại trả về null
 */
function checkMenuAccess(menuSvc, menu) {
    const access = session.department_access;
    if (!access || access.is_admin) {
        return null;
    }

    const rootApp = menuSvc.getMenu(menu.appID || menu.id);
    const rootXmlId = ((rootApp && rootApp.xmlid) || "").toLowerCase();
    const menuXmlId = ((menu && menu.xmlid) || "").toLowerCase();
    const rootName = (((rootApp && rootApp.name) || "")).toLowerCase();
    const menuName = (((menu && menu.name) || "")).toLowerCase();

    // 1. Chặn Settings & Apps cho người dùng không phải Quản trị viên
    const isSettingsOrApps = rootXmlId === "base.menu_administration" ||
                             rootXmlId === "base.menu_management" ||
                             menuXmlId.startsWith("base.menu_admin") ||
                             menuXmlId.startsWith("base.menu_manage") ||
                             rootName === "settings" ||
                             rootName.includes("cài đặt") ||
                             rootName === "apps" ||
                             rootName.includes("ứng dụng");

    if (isSettingsOrApps && !access.is_admin) {
        return _t("Bạn không có quyền truy cập Cài đặt hệ thống!");
    }

    // 2. KIỂM TRA THEO DANH SÁCH CHỨC NĂNG ĐỘNG (allowed_root_menu_ids)
    if (access.has_custom_permissions && access.allowed_root_menu_ids && access.allowed_root_menu_ids.length > 0) {
        const rootId = rootApp ? rootApp.id : menu.id;
        // Bỏ qua các ứng dụng tiện ích cơ bản nếu không cấu hình
        const isBasicUtility = rootName === "discuss" || rootName === "thảo luận" || rootName === "calendar" || rootName === "lịch";
        if (!isBasicUtility && !access.allowed_root_menu_ids.includes(rootId)) {
            const appDisplayName = (rootApp && rootApp.name) || menu.name || _t("này");
            return _t(`Bạn không có quyền truy cập chức năng "${appDisplayName}"! Vui lòng liên hệ Quản trị viên để được cấp quyền.`);
        }
    }

    // 3. KIỂM TRA THEO DANH SÁCH TAB NHỎ ĐỘNG (allowed_tab_menu_ids / allowed_tab_action_ids)
    // Nếu người dùng nhấn vào một tab nhỏ cụ thể (menu con có actionID)
    const isTabClick = menu.id !== (menu.appID || menu.id) && menu.actionID;
    if (isTabClick && access.has_custom_permissions && access.allowed_tab_menu_ids && access.allowed_tab_menu_ids.length > 0) {
        const isMenuAllowed = access.allowed_tab_menu_ids.includes(menu.id);
        const isActionAllowed = menu.actionID && access.allowed_tab_action_ids && access.allowed_tab_action_ids.includes(menu.actionID);
        if (!isMenuAllowed && !isActionAllowed) {
            const tabDisplayName = menu.name || _t("này");
            const parentName = (rootApp && rootApp.name) || "";
            return _t(`Bạn không có quyền truy cập tab "${tabDisplayName}"${parentName ? ' thuộc ' + parentName : ''}! Vui lòng liên hệ Quản trị viên để được cấp quyền.`);
        }
    }

    // 4. KIỂM TRA TƯƠNG THÍCH THEO CỜ PHÒNG BAN (CRM & HRM)
    // CRM
    const isCrm = rootXmlId.startsWith("crm.") ||
                  menuXmlId.startsWith("crm.") ||
                  rootName === "crm";

    if (isCrm && !access.can_crm) {
        return _t("Bạn không có quyền truy cập chức năng Quản lý Khách hàng (CRM)!");
    }

    // HRM & Nhân sự
    const isHr = rootXmlId.startsWith("hr.") ||
                 rootXmlId.startsWith("sgt_hrm.") ||
                 rootXmlId.startsWith("sgt_hr_") ||
                 menuXmlId.startsWith("hr.") ||
                 menuXmlId.startsWith("sgt_hrm.") ||
                 menuXmlId.startsWith("sgt_hr_") ||
                 rootName === "hrm" ||
                 rootName === "employees" ||
                 rootName.includes("nhân viên");

    if (isHr && !access.can_hr) {
        return _t("Bạn không có quyền truy cập chức năng Quản lý Nhân sự (HRM)!");
    }

    return null;
}

// -------------------------------------------------------------------------
// PATCH MENU SERVICE: Chặn khi người dùng click vào menu/app trên giao diện
// -------------------------------------------------------------------------
patch(menuService, {
    dependencies: [...menuService.dependencies, "dialog", "notification"],
    async start(env) {
        const originalService = await super.start(...arguments);
        const originalSelectMenu = originalService.selectMenu.bind(originalService);

        originalService.selectMenu = async function (menu) {
            menu = typeof menu === "number" ? originalService.getMenu(menu) : menu;
            if (!menu) {
                return;
            }

            // Kiểm tra thẩm quyền phân quyền Chức năng lớn & Tab nhỏ
            const deniedMessage = checkMenuAccess(originalService, menu);
            if (deniedMessage) {
                showAccessDenied(env, _t("Thông báo phân quyền"), deniedMessage);
                return;
            }

            // Nếu người dùng có quyền nhưng menu cha (root app) không có actionID trực tiếp,
            // tự động tìm tab con đầu tiên mà user ĐƯỢC PHÉP vào để mở mượt mà
            if (!menu.actionID) {
                const access = session.department_access;
                const allowedActionIds = access ? access.allowed_tab_action_ids : [];
                const allowedMenuIds = access ? access.allowed_tab_menu_ids : [];
                const firstActionId = findFirstAllowedActionId(originalService, menu, allowedActionIds, allowedMenuIds);
                if (firstActionId) {
                    return env.services.action.doAction(firstActionId, {
                        clearBreadcrumbs: true,
                        onActionReady: () => {
                            originalService.setCurrentMenu(menu);
                        },
                    });
                }
            }

            return originalSelectMenu(menu);
        };

        return originalService;
    },
});

// -------------------------------------------------------------------------
// PATCH ACTION SERVICE: Chặn khi người dùng truy cập qua URL hoặc phím tắt
// -------------------------------------------------------------------------
patch(actionService, {
    dependencies: [...actionService.dependencies, "dialog", "notification"],
    start(env) {
        const actionManager = super.start(...arguments);
        const originalDoAction = actionManager.doAction.bind(actionManager);

        actionManager.doAction = async function (actionRequest, options = {}) {
            const access = session.department_access;
            if (access && !access.is_admin) {
                let resModel = "";
                let xmlId = "";
                let actionId = false;

                if (typeof actionRequest === "string") {
                    xmlId = actionRequest.toLowerCase();
                } else if (typeof actionRequest === "number") {
                    actionId = actionRequest;
                } else if (actionRequest && typeof actionRequest === "object") {
                    resModel = (actionRequest.res_model || "").toLowerCase();
                    xmlId = (actionRequest.xml_id || "").toLowerCase();
                    actionId = actionRequest.id;
                }

                // Chặn CRM
                const isCrmAction = xmlId.startsWith("crm.") ||
                                    resModel === "crm.lead";
                if (isCrmAction && !access.can_crm) {
                    showAccessDenied(
                        env,
                        _t("Thông báo phân quyền CRM"),
                        _t("Bạn không có quyền truy cập chức năng Quản lý Khách hàng (CRM)!")
                    );
                    return;
                }

                // Chặn HRM / Nhân sự
                const isHrAction = xmlId.startsWith("hr.") ||
                                   xmlId.startsWith("sgt_hrm.") ||
                                   xmlId.startsWith("sgt_hr_") ||
                                   resModel === "hr.employee" ||
                                   resModel === "hrm.employee" ||
                                   resModel.startsWith("hrm.");
                if (isHrAction && !access.can_hr) {
                    showAccessDenied(
                        env,
                        _t("Thông báo phân quyền Nhân sự"),
                        _t("Bạn không có quyền truy cập chức năng Quản lý Nhân sự (HRM)!")
                    );
                    return;
                }

                // Chặn Tab nhỏ nếu cấu hình riêng
                if (actionId && access.has_custom_permissions && access.allowed_tab_action_ids && access.allowed_tab_action_ids.length > 0) {
                    if (!access.allowed_tab_action_ids.includes(actionId) && (isCrmAction || isHrAction)) {
                        showAccessDenied(
                            env,
                            _t("Thông báo phân quyền Tab"),
                            _t("Bạn không có quyền truy cập tab / chức năng này!")
                        );
                        return;
                    }
                }

                // Chặn Settings / Module Management
                const isSettingsAction = resModel === "res.config.settings" ||
                                         resModel === "ir.module.module" ||
                                         xmlId.startsWith("base.action_res_users") ||
                                         xmlId.startsWith("base.action_ir_module");
                if (isSettingsAction && !access.is_admin) {
                    showAccessDenied(
                        env,
                        _t("Thông báo bảo mật"),
                        _t("Bạn không có quyền truy cập Cài đặt hệ thống!")
                    );
                    return;
                }
            }

            return originalDoAction(actionRequest, options);
        };

        return actionManager;
    },
});
