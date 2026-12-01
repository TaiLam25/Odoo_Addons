/** @odoo-module **/

import { SearchPanel } from "@web/search/search_panel/search_panel";
import { patch } from "@web/core/utils/patch";
import { useState } from "@odoo/owl";

patch(SearchPanel.prototype, {
    setup() {
        super.setup(...arguments);
        this.collapseState = useState({});
    },

    toggleSectionCollapse(sectionId) {
        this.collapseState[sectionId] = !this.isSectionCollapsed(sectionId);
    },

    isSectionCollapsed(sectionId) {
        return this.collapseState[sectionId] !== false;
    }
});