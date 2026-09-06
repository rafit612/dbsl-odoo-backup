/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useRef } from "@web/owl2/utils";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { Component, proxy } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

/**
 * Upload field for Odoo-hosted lesson videos.
 *
 * Odoo's stock binary widget posts the whole file as part of the record write,
 * which gives no feedback at all on a multi-hundred-MB video. This uploads via
 * XMLHttpRequest instead so `xhr.upload.onprogress` can drive a real
 * percentage, then stores the resulting video record on the field.
 */
export class LocalVideoUpload extends Component {
    static template = "website_slides_external_video.LocalVideoUpload";
    static props = { ...standardFieldProps };

    setup() {
        this.state = proxy({
            progress: 0,
            uploading: false,
            error: "",
            filename: "",
        });
        this.fileInputRef = useRef("fileInput");
    }

    get uploadedName() {
        const value = this.props.record.data[this.props.name];
        return value ? value[1] : "";
    }

    onBrowse() {
        this.fileInputRef.el.click();
    }

    /**
     * Ask the browser for the clip's duration before uploading, so the lesson
     * can show it without needing ffprobe on the server.
     *
     * Screen-recorded WebM files very often report Infinity until the player
     * is forced to seek to the end - hence the large-seek dance below.
     */
    _readDuration(file) {
        return new Promise((resolve) => {
            let settled = false;
            const done = (value) => {
                if (settled) return;
                settled = true;
                URL.revokeObjectURL(url);
                resolve(Number.isFinite(value) && value > 0 ? value : 0);
            };
            const url = URL.createObjectURL(file);
            const probe = document.createElement("video");
            probe.preload = "metadata";
            probe.muted = true;
            probe.onloadedmetadata = () => {
                if (probe.duration === Infinity) {
                    probe.ontimeupdate = () => {
                        probe.ontimeupdate = null;
                        done(probe.duration);
                    };
                    probe.currentTime = 1e101; // forces the real duration
                } else {
                    done(probe.duration);
                }
            };
            probe.onerror = () => done(0);
            setTimeout(() => done(0), 15000); // never block the upload
            probe.src = url;
        });
    }

    async onFileChange(ev) {
        const file = ev.target.files[0];
        if (!file) {
            return;
        }
        const record = this.props.record;
        this.state.error = "";
        this.state.uploading = true;
        this.state.progress = 0;
        this.state.filename = file.name;

        const duration = await this._readDuration(file);
        const formData = new FormData();
        formData.append("upload", file);
        if (duration) {
            formData.append("duration", duration);
        }
        formData.append("name", record.data.name || file.name);
        const channel = record.data.channel_id;
        if (channel) {
            formData.append("channel_id", channel[0]);
        }
        const existing = record.data[this.props.name];
        if (existing) {
            // Re-uploading onto an existing record replaces its file.
            formData.append("video_id", existing[0]);
        }

        try {
            const result = await this._xhrUpload(formData);
            await record.update({ [this.props.name]: [result.id, result.name] });
        } catch (err) {
            this.state.error = err.message || _t("Upload failed.");
        } finally {
            this.state.uploading = false;
            ev.target.value = "";
        }
    }

    _xhrUpload(formData) {
        return new Promise((resolve, reject) => {
            const xhr = new XMLHttpRequest();
            xhr.open("POST", "/elearning/local_video/upload", true);
            xhr.upload.addEventListener("progress", (ev) => {
                if (ev.lengthComputable) {
                    this.state.progress = Math.round((ev.loaded / ev.total) * 100);
                }
            });
            xhr.onload = () => {
                let payload = {};
                try {
                    payload = JSON.parse(xhr.responseText);
                } catch (e) {
                    // fall through to the generic error below
                }
                if (xhr.status >= 200 && xhr.status < 300 && payload.id) {
                    resolve(payload);
                } else {
                    reject(new Error(payload.error || _t("Upload failed (%s).", xhr.status)));
                }
            };
            xhr.onerror = () => reject(new Error(_t("Network error during upload.")));
            xhr.onabort = () => reject(new Error(_t("Upload cancelled.")));
            xhr.send(formData);
        });
    }
}

registry.category("fields").add("local_video_upload", {
    component: LocalVideoUpload,
    supportedTypes: ["many2one"],
});
