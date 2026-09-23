import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { Component, onMounted, usePlugin } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { useDropdownState } from "@web/core/dropdown/dropdown_hooks";
import { ActionPlugin } from "@web/webclient/actions/action_plugin";

export class Bookmark extends Component {
    static components = { Dropdown, DropdownItem };
    static props = [];
    static template = "dbsl_info_board.Bookmark";

    setup() {
        this.action = usePlugin(ActionPlugin);
        this.dropdown = useDropdownState();
        this.fetchDeferred = Promise.withResolvers();
        this.bookmarks = [];

        onMounted(() => {
            this.fetchBookmarks();
        });
    }

    openMyBookmarks() {
        this.dropdown.close();
        this.action.doAction("dbsl_info_board.menu_bookmark_action_my_bookmarks", { clearBreadcrumbs: true });
    }

    openBookmark(bookmark) {
        window.open(bookmark.url, bookmark.target);
    }

    onBeforeOpen() {
        const fetchDeferred = this.fetchDeferred;
        this.fetchBookmarks();
        return fetchDeferred.promise;
    }

    async fetchBookmarks() {
        const fetchDeferred = this.fetchDeferred;
        rpc("/web/menu_bookmark/data").then(
            (data) => {
                this.bookmarks = data;
                fetchDeferred.resolve(data);
            },
            (error) => {
                fetchDeferred.reject(error);
            }
        );
        this.fetchDeferred = Promise.withResolvers();
    }
}

registry
    .category("systray")
    .add("dbsl_info_board.bookmark", { Component: Bookmark }, { sequence: 10 });
