/** @odoo-module **/

import { rpc } from "@web/core/network/rpc";
import { _t } from "@web/core/l10n/translation";

const PREVIEW_ID = "o_dm_preview_overlay";

function htmlEscape(value) {
    return String(value || "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

function showToast(message, type = "info") {
    let toast = document.querySelector(".o_dm_toast");
    if (!toast) {
        toast = document.createElement("div");
        toast.className = "o_dm_toast";
        document.body.appendChild(toast);
    }
    toast.className = `o_dm_toast o_dm_toast_${type}`;
    toast.textContent = message;
    window.clearTimeout(toast._hideTimer);
    toast._hideTimer = window.setTimeout(() => toast.remove(), 3500);
}

export function closePreview() {
    document.getElementById(PREVIEW_ID)?.remove();
}

function renderPreviewBody(documentData) {
    const contentUrl = htmlEscape(documentData.content_url);
    const previewUrl = htmlEscape(documentData.preview_url || documentData.content_url);
    const externalUrl = htmlEscape(documentData.url);
    const mimetype = htmlEscape(documentData.mimetype);
    const name = htmlEscape(documentData.name);

    switch (documentData.preview_type) {
        case "image":
            return `<div class="o_dm_viewer_media o_dm_image_viewer">
                <img class="o_dm_zoomable_image" src="${contentUrl}" alt="${name}" data-zoom="1"/>
                <div class="o_dm_image_tools">
                    <button type="button" data-dm-img="zoom-out" title="${_t("Zoom Out")}"><i class="oi" data-icon="remove"></i></button>
                    <button type="button" data-dm-img="reset" title="${_t("Reset")}"><i class="oi" data-icon="search"></i></button>
                    <button type="button" data-dm-img="zoom-in" title="${_t("Zoom In")}"><i class="oi" data-icon="add"></i></button>
                    <button type="button" data-dm-img="rotate" title="${_t("Rotate")}"><i class="oi" data-icon="refresh"></i></button>
                </div>
            </div>`;
        case "pdf":
            return `<iframe class="o_dm_viewer_iframe" src="${contentUrl}#toolbar=1&navpanes=1"></iframe>`;
        case "text":
        case "spreadsheet":
        case "office":
            if (documentData.can_preview && previewUrl) {
                return `<iframe class="o_dm_viewer_iframe" src="${previewUrl}"></iframe>`;
            }
            return `<div class="o_dm_viewer_empty">
                <i class="oi" data-icon="article"></i>
                <h4>${_t("Preview not available")}</h4>
                <p>${_t("This file is stored safely. Download it to view or edit locally.")}</p>
            </div>`;
        case "video":
            return `<div class="o_dm_viewer_media"><video controls src="${contentUrl}" type="${mimetype}"></video></div>`;
        case "audio":
            return `<div class="o_dm_viewer_audio"><audio controls src="${contentUrl}" type="${mimetype}"></audio></div>`;
        case "url":
            return `<iframe class="o_dm_viewer_iframe" src="${previewUrl || externalUrl}" allow="autoplay; encrypted-media; picture-in-picture" allowfullscreen="allowfullscreen"></iframe>
                    <div class="o_dm_url_hint">${_t("If the website blocks preview, use Open Link.")}</div>`;
        default:
            return `<div class="o_dm_viewer_empty">
                <i class="oi" data-icon="article"></i>
                <h4>${_t("Preview not available")}</h4>
                <p>${_t("Download the file to view it locally.")}</p>
            </div>`;
    }
}

function wireImageControls(overlay) {
    const image = overlay.querySelector(".o_dm_zoomable_image");
    if (!image) {
        return;
    }
    let zoom = 1;
    let rotate = 0;
    const apply = () => {
        image.dataset.zoom = String(zoom);
        image.style.transform = `scale(${zoom}) rotate(${rotate}deg)`;
        image.classList.toggle("o_dm_image_is_zoomed", zoom > 1);
    };
    overlay.querySelectorAll("[data-dm-img]").forEach((button) => {
        button.addEventListener("click", (ev) => {
            ev.preventDefault();
            ev.stopPropagation();
            const action = button.dataset.dmImg;
            if (action === "zoom-in") {
                zoom = Math.min(zoom + 0.25, 4);
            } else if (action === "zoom-out") {
                zoom = Math.max(zoom - 0.25, 0.25);
            } else if (action === "rotate") {
                rotate = (rotate + 90) % 360;
            } else {
                zoom = 1;
                rotate = 0;
            }
            apply();
        });
    });
}

async function shareDocument(documentId) {
    try {
        const result = await rpc("/document_management/share_document", { document_id: Number(documentId) });
        if (result.error) {
            showToast(result.error, "danger");
            return;
        }
        const input = document.querySelector(`#${PREVIEW_ID} .o_dm_share_url input`);
        const wrapper = document.querySelector(`#${PREVIEW_ID} .o_dm_share_url`);
        if (input && wrapper) {
            wrapper.classList.remove("d-none");
            input.value = result.share_url;
            input.select();
        }
        try {
            await navigator.clipboard.writeText(result.share_url);
            showToast(_t("Share link copied."), "success");
        } catch {
            showToast(_t("Share link created."), "success");
        }
    } catch (error) {
        console.error(error);
        showToast(_t("Could not create share link."), "danger");
    }
}

function renderPreviewOverlay(documentData, options = {}) {
    const { onEdit, onAction, onShare, records = [] } = options;
    closePreview();
    const overlay = document.createElement("section");
    overlay.id = PREVIEW_ID;
    overlay.className = "o_dm_preview_overlay";

    const downloadButton = documentData.download_url
        ? `<a class="o_dm_top_btn" href="${htmlEscape(documentData.download_url)}"><i class="oi me-1" data-icon="download"></i>${_t("Download")}</a>`
        : "";
    const openButton = documentData.url
        ? `<a class="o_dm_top_btn" href="${htmlEscape(documentData.url)}" target="_blank" rel="noopener"><i class="oi me-1" data-icon="open_in_new"></i>${_t("Open Link")}</a>`
        : "";
    const tags = (documentData.tags || [])
        .map((tag) => `<span class="badge text-bg-secondary me-1">${htmlEscape(tag.name)}</span>`)
        .join("");

    const actionsMenu = onAction ? `
        <div class="o_dm_actions_wrap">
            <button type="button" class="o_dm_top_btn o_dm_actions_toggle"><i class="oi me-1" data-icon="settings"></i>${_t("Actions")}</button>
            <div class="o_dm_actions_menu d-none">
                <button type="button" data-dm-action="duplicate"><i class="oi" data-icon="content_copy"></i>${_t("Duplicate")}</button>
                <button type="button" data-dm-action="trash"><i class="oi" data-icon="delete"></i>${_t("Move to Trash")}</button>
                <div class="o_dm_new_sep"></div>
                <button type="button" data-dm-action="rename"><i class="oi" data-icon="edit"></i>${_t("Rename / Info & Tags")}</button>
                <button type="button" data-dm-action="move"><i class="oi" data-icon="login"></i>${_t("Move")}</button>
                <button type="button" data-dm-action="lock"><i class="oi" data-icon="lock"></i>${_t("Lock / Unlock")}</button>
                <button type="button" data-dm-action="copy_link"><i class="oi" data-icon="link"></i>${_t("Copy Links")}</button>
            </div>
        </div>` : "";

    const index = records.indexOf(documentData.id);
    const prevId = index > 0 ? records[index - 1] : null;
    const nextId = index >= 0 && index < records.length - 1 ? records[index + 1] : null;
    const navButtons = `
        ${prevId ? `<button type="button" class="o_dm_nav_btn o_dm_nav_prev" title="${_t("Previous")}"><i class="oi" data-icon="chevron_left"></i></button>` : ""}
        ${nextId ? `<button type="button" class="o_dm_nav_btn o_dm_nav_next" title="${_t("Next")}"><i class="oi" data-icon="chevron_right"></i></button>` : ""}`;

    overlay.innerHTML = `
        <div class="o_dm_viewer_topbar">
            <div class="o_dm_viewer_title" title="${htmlEscape(documentData.name)}">
                <button type="button" class="o_dm_icon_btn o_dm_preview_close" title="${_t("Back")}"><i class="oi" data-icon="arrow_back"></i></button>
                <span>${htmlEscape(documentData.name)}</span>
            </div>
            <div class="o_dm_viewer_actions">
                ${actionsMenu}
                <button type="button" class="o_dm_top_btn o_dm_edit_btn"><i class="oi me-1" data-icon="edit"></i>${_t("Edit")}</button>
                ${downloadButton}
                <button type="button" class="o_dm_top_btn o_dm_share_btn"><i class="oi me-1" data-icon="share"></i>${_t("Share")}</button>
                ${openButton}
                <button type="button" class="o_dm_icon_btn o_dm_preview_close" title="${_t("Close")}"><i class="oi" data-icon="close"></i></button>
            </div>
        </div>
        <div class="o_dm_viewer_main">
            <div class="o_dm_viewer_content">${navButtons}${renderPreviewBody(documentData)}</div>
            <aside class="o_dm_viewer_details">
                <h4>${_t("Details")}</h4>
                <div class="o_dm_meta_row"><strong>${_t("Type")}</strong><span>${htmlEscape(documentData.preview_type)}</span></div>
                <div class="o_dm_meta_row"><strong>${_t("Size")}</strong><span>${htmlEscape(documentData.file_size_display || "-")}</span></div>
                <div class="o_dm_meta_row"><strong>${_t("Owner")}</strong><span>${htmlEscape(documentData.owner || "-")}</span></div>
                <div class="o_dm_meta_row"><strong>${_t("Folder")}</strong><span>${htmlEscape(documentData.folder || "-")}</span></div>
                <div class="o_dm_meta_row"><strong>${_t("Contact")}</strong><span>${htmlEscape(documentData.partner || "-")}</span></div>
                <div class="o_dm_meta_row"><strong>${_t("Modified")}</strong><span>${htmlEscape(documentData.write_date || "-")}</span></div>
                <div class="o_dm_tags mt-2">${tags}</div>
                <div class="o_dm_share_url mt-3 ${documentData.share_url ? "" : "d-none"}">
                    <label>${_t("Share link")}</label>
                    <input type="text" readonly="readonly" value="${htmlEscape(documentData.share_url || "")}"/>
                </div>
            </aside>
        </div>`;

    document.body.appendChild(overlay);
    overlay.querySelectorAll(".o_dm_preview_close").forEach((button) => button.addEventListener("click", closePreview));
    const shareButton = overlay.querySelector(".o_dm_share_btn");
    if (onShare) {
        shareButton?.addEventListener("click", () => {
            closePreview();
            onShare(documentData.id);
        });
    } else {
        shareButton?.addEventListener("click", () => shareDocument(documentData.id));
    }
    const editButton = overlay.querySelector(".o_dm_edit_btn");
    if (onEdit) {
        editButton?.addEventListener("click", () => {
            closePreview();
            onEdit(documentData.id);
        });
    } else {
        editButton?.remove();
    }
    // Actions dropdown
    const actionsToggle = overlay.querySelector(".o_dm_actions_toggle");
    const actionsMenuEl = overlay.querySelector(".o_dm_actions_menu");
    actionsToggle?.addEventListener("click", (ev) => {
        ev.stopPropagation();
        actionsMenuEl?.classList.toggle("d-none");
    });
    overlay.addEventListener("click", () => actionsMenuEl?.classList.add("d-none"));
    overlay.querySelectorAll("[data-dm-action]").forEach((button) => {
        button.addEventListener("click", () => {
            actionsMenuEl?.classList.add("d-none");
            onAction?.(button.dataset.dmAction, documentData.id);
        });
    });
    // Prev / next navigation
    overlay.querySelector(".o_dm_nav_prev")?.addEventListener("click", () => {
        openPreview(prevId, options);
    });
    overlay.querySelector(".o_dm_nav_next")?.addEventListener("click", () => {
        openPreview(nextId, options);
    });
    wireImageControls(overlay);
}

export async function openPreview(documentId, options = {}) {
    if (!documentId) {
        return;
    }
    try {
        const data = await rpc("/document_management/preview_data", { document_id: Number(documentId) });
        if (data.error) {
            showToast(data.error, "danger");
            return;
        }
        renderPreviewOverlay(data, options);
    } catch (error) {
        console.error(error);
        showToast(_t("Could not open document preview."), "danger");
    }
}

document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") {
        closePreview();
    }
});
