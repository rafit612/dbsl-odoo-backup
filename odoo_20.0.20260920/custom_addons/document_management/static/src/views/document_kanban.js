/** @odoo-module **/

import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { SearchModel } from "@web/search/search_model";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { onMounted, onWillUnmount, usePlugin } from "@odoo/owl";
import { openPreview, closePreview } from "../js/document_preview";

const DROP_OVERLAY_ID = "o_dm_drop_overlay";
const CARD_DRAG_TYPE = "text/dm-document-id";

export class DocumentSearchModel extends SearchModel {
    /**
     * Entering a folder must show its direct contents only (like the
     * Enterprise file manager), not the folder itself plus the whole
     * subtree that the default "child_of" operator would return.
     */
    _getCategoryDomain(excludedCategoryId) {
        const domain = super._getCategoryDomain(excludedCategoryId);
        for (const leaf of domain) {
            if (leaf[0] === "folder_id" && leaf[1] === "child_of") {
                leaf[1] = "=";
            }
        }
        return domain;
    }
}

export class DocumentKanbanController extends KanbanController {
    setup() {
        super.setup();
        this.dialogService = useService("dialog");
        this.notification = usePlugin(NotificationPlugin);
        this.orm = useService("orm");

        this._onDragStart = (ev) => {
            const card = ev.target.closest?.(".o_dm_card[data-document-id]");
            if (card) {
                ev.dataTransfer.setData(CARD_DRAG_TYPE, card.dataset.documentId);
                ev.dataTransfer.effectAllowed = "move";
            }
        };
        this._onDragOver = (ev) => {
            if (ev.dataTransfer?.types?.includes("Files")) {
                ev.preventDefault();
                this._showDropOverlay();
            } else if (ev.dataTransfer?.types?.includes(CARD_DRAG_TYPE)) {
                ev.preventDefault();
                const folderCard = ev.target.closest?.(".o_dm_folder_card");
                document.querySelectorAll(".o_dm_drop_target").forEach(
                    (el) => el.classList.remove("o_dm_drop_target"));
                folderCard?.classList.add("o_dm_drop_target");
            }
        };
        this._onDragLeave = (ev) => {
            if (ev.clientX <= 0 || ev.clientY <= 0 ||
                ev.clientX >= window.innerWidth || ev.clientY >= window.innerHeight) {
                this._hideDropOverlay();
            }
        };
        this._onDrop = (ev) => {
            const movedId = ev.dataTransfer?.getData(CARD_DRAG_TYPE);
            document.querySelectorAll(".o_dm_drop_target").forEach(
                (el) => el.classList.remove("o_dm_drop_target"));
            if (movedId) {
                ev.preventDefault();
                const folderCard = ev.target.closest?.(".o_dm_folder_card");
                if (folderCard && folderCard.dataset.documentId !== movedId) {
                    this.moveDocument(
                        Number(movedId), Number(folderCard.dataset.documentId));
                }
                return;
            }
            if (!ev.dataTransfer?.files?.length) {
                return;
            }
            ev.preventDefault();
            this._hideDropOverlay();
            const folderCard = ev.target.closest?.(".o_dm_folder_card");
            const folderId = folderCard
                ? Number(folderCard.dataset.documentId)
                : this.currentFolderId;
            this.uploadFiles(ev.dataTransfer.files, folderId);
        };

        // Explicit folder-card click: drill down reliably regardless of how
        // the kanban record dispatches its global click (capture phase).
        this._onFolderClick = (ev) => {
            const card = ev.target.closest?.(".o_dm_folder_card[data-document-id]");
            if (!card || ev.target.closest(
                "button, a, input, .o_field_widget, [data-bs-toggle]")) {
                return;
            }
            ev.preventDefault();
            ev.stopPropagation();
            this.openFolder(Number(card.dataset.documentId));
        };

        onMounted(() => {
            window.addEventListener("click", this._onFolderClick, true);
            window.addEventListener("dragstart", this._onDragStart);
            window.addEventListener("dragover", this._onDragOver);
            window.addEventListener("dragleave", this._onDragLeave);
            window.addEventListener("drop", this._onDrop);
        });
        onWillUnmount(() => {
            window.removeEventListener("click", this._onFolderClick, true);
            window.removeEventListener("dragstart", this._onDragStart);
            window.removeEventListener("dragover", this._onDragOver);
            window.removeEventListener("dragleave", this._onDragLeave);
            window.removeEventListener("drop", this._onDrop);
            this._hideDropOverlay();
            closePreview();
        });
    }

    openFolder(folderId) {
        const section = this.folderSection;
        if (!section || !folderId) {
            return;
        }
        if (section.activeValueId !== folderId) {
            this.env.searchModel.toggleCategoryValue(section.id, folderId);
        }
    }

    async moveDocument(documentId, folderId) {
        try {
            await this.orm.write("document.document", [documentId],
                { folder_id: folderId });
            this.notification.add(_t("Document moved."), { type: "success" });
            await this.refreshData();
        } catch (error) {
            console.error(error);
            this.notification.add(
                _t("Could not move the document."), { type: "danger" });
        }
    }

    // ------------------------------------------------------------------
    // Folder context (from the search panel, via the SearchModel API)
    // ------------------------------------------------------------------
    get folderSection() {
        return this.env.searchModel.categories.find(
            (category) => category.fieldName === "folder_id");
    }

    get currentFolderId() {
        const section = this.folderSection;
        const value = section && section.activeValueId;
        return typeof value === "number" ? value : false;
    }

    async refreshData() {
        await this.model.load();
        // refresh the search panel sections so new/moved folders appear
        // immediately (their values are cached by the SearchModel)
        const searchModel = this.env.searchModel;
        if (searchModel && typeof searchModel._notify === "function") {
            await searchModel._notify();
        }
    }

    // ------------------------------------------------------------------
    // Record opening: folder = drill down, file/link = preview
    // ------------------------------------------------------------------
    async openRecord(record, options) {
        if (record.data.type === "folder") {
            const section = this.folderSection;
            if (section) {
                this.openFolder(record.resId);
                return;
            }
        } else {
            return openPreview(record.resId, this.previewOptions());
        }
        return super.openRecord(record, options);
    }

    previewOptions() {
        return {
            records: this.model.root.records
                .filter((rec) => rec.data.type !== "folder")
                .map((rec) => rec.resId),
            onEdit: (documentId) => this.openDocumentForm(documentId),
            onShare: (documentId) => this.openShareDialog(documentId),
            onAction: (action, documentId) =>
                this.onPreviewAction(action, documentId),
        };
    }

    async openShareDialog(documentId) {
        // mark as shared so the link exists, then open the share dialog
        await this.orm.call("document.document", "action_share", [[documentId]]);
        this.dialogService.add(FormViewDialog, {
            resModel: "document.document",
            resId: documentId,
            title: _t("Share Document"),
            context: {
                form_view_ref: "document_management.document_document_view_form_share",
            },
            onRecordSaved: () => this.refreshData(),
        });
    }

    async onPreviewAction(action, documentId) {
        const Doc = "document.document";
        try {
            switch (action) {
                case "duplicate": {
                    await this.orm.call(Doc, "copy", [[documentId]]);
                    this.notification.add(_t("Document duplicated."), { type: "success" });
                    break;
                }
                case "trash": {
                    closePreview();
                    await this.orm.call(Doc, "action_move_to_trash", [[documentId]]);
                    this.notification.add(_t("Moved to trash."), { type: "success" });
                    break;
                }
                case "rename": {
                    closePreview();
                    this.dialogService.add(FormViewDialog, {
                        resModel: Doc,
                        resId: documentId,
                        title: _t("Info & Tags"),
                        context: {
                            form_view_ref: "document_management.document_document_view_form_dialog",
                        },
                        onRecordSaved: () => this.refreshData(),
                    });
                    return;
                }
                case "move": {
                    closePreview();
                    this.actionService.doAction({
                        type: "ir.actions.act_window",
                        res_model: "document.operation.wizard",
                        views: [[false, "form"]],
                        target: "new",
                        name: _t("Move Document"),
                        context: { active_ids: [documentId],
                                   default_operation: "move" },
                    }, { onClose: () => this.refreshData() });
                    return;
                }
                case "lock": {
                    await this.orm.call(Doc, "action_lock", [[documentId]]);
                    this.notification.add(_t("Lock toggled."), { type: "success" });
                    break;
                }
                case "copy_link": {
                    const [data] = await this.orm.read(
                        Doc, [documentId], ["share_url", "is_shared"]);
                    if (!data.is_shared || !data.share_url) {
                        await this.orm.call(Doc, "action_share", [[documentId]]);
                        const [fresh] = await this.orm.read(
                            Doc, [documentId], ["share_url"]);
                        data.share_url = fresh.share_url;
                    }
                    await navigator.clipboard.writeText(data.share_url);
                    this.notification.add(_t("Share link copied."), { type: "success" });
                    return;
                }
            }
            await this.refreshData();
        } catch (error) {
            console.error(error);
            this.notification.add(_t("Action failed."), { type: "danger" });
        }
    }

    openDocumentForm(documentId) {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: "document.document",
            res_id: documentId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    // ------------------------------------------------------------------
    // New menu actions
    // ------------------------------------------------------------------
    onQuickUpload() {
        const input = document.createElement("input");
        input.type = "file";
        input.multiple = true;
        input.classList.add("d-none");
        document.body.appendChild(input);
        input.addEventListener("change", async () => {
            await this.uploadFiles(input.files, this.currentFolderId);
            input.remove();
        });
        input.click();
    }

    async uploadFiles(files, folderId) {
        if (!files || !files.length) {
            return;
        }
        const formData = new FormData();
        [...files].forEach((file) => formData.append("files", file, file.name));
        if (folderId) {
            formData.append("folder_id", folderId);
        }
        try {
            const response = await fetch("/document_management/upload", {
                method: "POST",
                body: formData,
                credentials: "same-origin",
            });
            const result = await response.json();
            this.notification.add(
                _t("%s file(s) uploaded", result.count || 0),
                { type: "success" });
            await this.refreshData();
        } catch (error) {
            console.error(error);
            this.notification.add(_t("Upload failed."), { type: "danger" });
        }
    }

    _openQuickForm(title, context) {
        this.dialogService.add(FormViewDialog, {
            resModel: "document.document",
            title,
            context: {
                form_view_ref: "document_management.document_document_view_form_dialog",
                default_folder_id: this.currentFolderId || false,
                ...context,
            },
            onRecordSaved: () => this.refreshData(),
        });
    }

    onNewFolder() {
        this._openQuickForm(_t("New Folder"), { default_type: "folder" });
    }

    onNewLink() {
        this._openQuickForm(_t("New Link"), { default_type: "url" });
    }

    onNewRequest() {
        this._openQuickForm(_t("Request Document"), { default_type: "binary" });
    }

    async onNewSpreadsheet() {
        try {
            const result = await rpc("/document_management/create_quick", {
                action: "spreadsheet",
                name: _t("New Spreadsheet"),
                folder_id: this.currentFolderId || false,
            });
            if (result.error) {
                this.notification.add(result.error, { type: "danger" });
                return;
            }
            await this.refreshData();
            await openPreview(result.id, this.previewOptions());
        } catch (error) {
            console.error(error);
            this.notification.add(_t("Could not create spreadsheet."), { type: "danger" });
        }
    }

    // ------------------------------------------------------------------
    // Drop overlay
    // ------------------------------------------------------------------
    _showDropOverlay() {
        if (document.getElementById(DROP_OVERLAY_ID)) {
            return;
        }
        const overlay = document.createElement("div");
        overlay.id = DROP_OVERLAY_ID;
        overlay.className = "o_dm_drop_overlay";
        overlay.innerHTML =
            `<div><i class="oi" data-icon="cloud_upload"></i>` +
            `<strong>${_t("Drop files to upload")}</strong>` +
            `<span>${_t("Drop on a folder card to upload inside that folder")}</span></div>`;
        document.body.appendChild(overlay);
    }

    _hideDropOverlay() {
        document.getElementById(DROP_OVERLAY_ID)?.remove();
    }
}

export const documentKanbanView = {
    ...kanbanView,
    Controller: DocumentKanbanController,
    SearchModel: DocumentSearchModel,
    buttonTemplate: "document_management.KanbanButtons",
};

registry.category("views").add("document_management_kanban", documentKanbanView);
