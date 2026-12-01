/** @odoo-module **/
import { onMounted, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";

const viewRegistry = registry.category("views");
const WIDTH_KEY = "sgt_crm002_sidebar_width";
const SECTION_KEY = "sgt_crm002_sidebar_sections";
const DEFAULT_WIDTH = 236;
const MIN_WIDTH = 180;
const MAX_WIDTH = 520;

function readSidebarWidth() {
    try {
        const val = Number(window.localStorage.getItem(WIDTH_KEY));
        if (val >= MIN_WIDTH && val <= MAX_WIDTH) {
            return val;
        }
    } catch (_error) {
        /* ignore */
    }
    return DEFAULT_WIDTH;
}

function writeSidebarWidth(width) {
    try {
        window.localStorage.setItem(WIDTH_KEY, String(width));
    } catch (_error) {
        /* ignore */
    }
}

function readSectionState() {
    try {
        const raw = window.localStorage.getItem(SECTION_KEY);
        if (raw) {
            return JSON.parse(raw);
        }
    } catch (_error) {
        /* ignore */
    }
    return { sec_campaign: true, sec_bin: false };
}

function writeSectionState(state) {
    try {
        window.localStorage.setItem(SECTION_KEY, JSON.stringify(state));
    } catch (_error) {
        /* ignore */
    }
}

function patchBinSidebar(viewName) {
    const viewDef = viewRegistry.get(viewName, null);
    if (!viewDef || !viewDef.Controller) {
        return;
    }
    patch(viewDef.Controller.prototype, {
        setup() {
            super.setup();
            this.crm002State.binGroup = null;
            this.crm002State.sidebarWidth = readSidebarWidth();
            const savedSections = readSectionState();
            this.crm002State.open.sec_campaign = savedSections.sec_campaign !== false;
            this.crm002State.open.sec_bin = this.props.context?.sgt_in_bin ? true : !!savedSections.sec_bin;
            onWillStart(async () => {
                try {
                    const data = await this.crm002Orm.call("sgt.crm002.service", "bootstrap", []);
                    this.crm002State.binGroup = data.bin_group || null;
                } catch (_error) {
                    this.crm002State.binGroup = null;
                }
            });
            onMounted(() => {
                this.crm002ApplySidebarWidth(this.crm002State.sidebarWidth);
            });
        },
        crm002ToggleSection(name) {
            const key = `sec_${name}`;
            this.crm002State.open[key] = this.crm002State.open[key] === false;
            writeSectionState({
                sec_campaign: this.crm002State.open.sec_campaign !== false,
                sec_bin: this.crm002State.open.sec_bin !== false,
            });
        },
        crm002ApplySidebarWidth(width) {
            const container = this.__owl__?.bdom?.el?.closest?.(".sgt002-native-kanban")
                || document.querySelector(".sgt002-native-kanban");
            if (container) {
                container.style.setProperty("--sgt-bin-sidebar-width", `${width}px`);
            }
        },
        crm002StartResize(ev) {
            ev.preventDefault();
            const resizer = ev.currentTarget;
            const sidebar = resizer?.closest(".sgt002-native-sidebar");
            const container = sidebar?.closest(".sgt002-native-kanban");
            if (!sidebar || !container) {
                return;
            }
            resizer.classList.add("is-resizing");
            const startX = ev.clientX;
            const startWidth = sidebar.getBoundingClientRect().width;
            let latestWidth = startWidth;

            const onMove = (moveEv) => {
                const next = Math.round(startWidth + (moveEv.clientX - startX));
                latestWidth = Math.max(MIN_WIDTH, Math.min(MAX_WIDTH, next));
                this.crm002State.sidebarWidth = latestWidth;
                container.style.setProperty("--sgt-bin-sidebar-width", `${latestWidth}px`);
            };
            const onUp = () => {
                resizer.classList.remove("is-resizing");
                document.removeEventListener("mousemove", onMove);
                document.removeEventListener("mouseup", onUp);
                writeSidebarWidth(latestWidth);
            };
            document.addEventListener("mousemove", onMove);
            document.addEventListener("mouseup", onUp);
        },
        get crm002ActiveCode() {
            if (this.props.context?.sgt_in_bin) {
                return false;
            }
            return super.crm002ActiveCode;
        },
        get crm002ActiveBinCode() {
            return this.props.context?.sgt_bin_funnel_code || false;
        },
        get crm002IsBinAll() {
            return Boolean(this.props.context?.sgt_bin_all);
        },
        async crm002OpenBinAll() {
            try {
                const action = await this.crm002Orm.call("sgt.crm002.service", "open_bin_all", [], {
                    department_id: this.crm002State.isAdmin ? (this.crm002State.deptId || false) : false,
                    user_id: this.crm002State.isAdmin ? (this.crm002State.userId || false) : false,
                });
                return this.crm002Action.doAction(action);
            } catch (err) {
                this.crm002Notification.add(err?.data?.message || err?.message || "Cannot open Bin.", {
                    type: "danger",
                });
            }
        },
        async crm002OpenBulkRestore() {
            try {
                const action = await this.crm002Orm.call("sgt.crm002.service", "open_bin_restore", []);
                return this.crm002Action.doAction(action);
            } catch (err) {
                this.crm002Notification.add(err?.data?.message || err?.message || "Cannot open Restore.", {
                    type: "danger",
                });
            }
        },
        async crm002SelectBinFunnel(funnel) {
            if (!funnel) {
                return;
            }
            try {
                const action = await this.crm002Orm.call("sgt.crm002.service", "open_bin", [funnel.code], {
                    department_id: this.crm002State.isAdmin ? (this.crm002State.deptId || false) : false,
                    user_id: this.crm002State.isAdmin ? (this.crm002State.userId || false) : false,
                });
                return this.crm002Action.doAction(action);
            } catch (err) {
                this.crm002Notification.add(err?.data?.message || err?.message || "Cannot open Bin funnel.", {
                    type: "danger",
                });
            }
        },
    });
}

patchBinSidebar("sgt_crm002_pipeline");
patchBinSidebar("sgt_crm002_intake");
