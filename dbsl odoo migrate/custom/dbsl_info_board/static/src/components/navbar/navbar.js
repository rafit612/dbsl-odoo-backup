import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";

patch(NavBar.prototype, {
    setup() {
        super.setup();
        const root = this.menuService.getMenuAsTree("root").childrenTree;
        this.menuApp = root.find(app => app.xmlid === "dbsl_info_board.dbsl_info_board_root");
    },
    onClickMenu() {
        this._onMenuClicked(this.menuApp);
    },
});
