/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { patch } from "@web/core/utils/patch";
import { WebsiteSlidesFullscreen } from "@website_slides/interactions/slides_course_fullscreen";

const SAVE_EVERY_MS = 10000; // how often playback position is persisted
const COMPLETE_AT = 0.9; // same threshold the core YouTube integration uses

function _attachVideoSource(video, url, kind) {
    if (kind === "hls" && window.Hls && window.Hls.isSupported()) {
        const hls = new window.Hls({ capLevelToPlayerSize: true });
        hls.loadSource(url);
        hls.attachMedia(video);
        video._hlsInstance = hls;
    } else {
        video.src = url;
    }
}

function _initPlyr(video) {
    if (!window.Plyr) return null;
    return new window.Plyr(video, {
        controls: [
            "play-large", "play", "progress", "current-time", "duration",
            "mute", "volume", "settings", "fullscreen",
        ],
        settings: ["quality", "speed"],
        speed: { selected: 1, options: [0.75, 1, 1.25, 1.5, 1.75, 2] },
        // No `ratio` here on purpose: the wrapper already enforces 16:9, and
        // letting Plyr apply its own would box the video twice.
    });
}

/**
 * Floating identity watermark.
 *
 * Deliberately unpredictable: it fades in somewhere random, sits for a random
 * spell, fades out, stays gone for a random spell, then reappears elsewhere.
 * The element JUMPS rather than slides (no CSS transition on top/left), because
 * animating between positions draws a traceable path that both looks like a
 * pattern and is easy to crop or mask out. Colour flips between light and dark
 * so it cannot be blended away against one kind of footage.
 */
function _startWatermark(wrapper, text) {
    const wm = wrapper.querySelector(".o_wslides_external_video_watermark");
    if (!wm) return;
    if (!text) {
        wm.style.display = "none";
        return;
    }
    wm.textContent = text;
    wm.style.opacity = "0";

    const rand = (min, max) => min + Math.random() * (max - min);

    const place = () => {
        // Keep it fully inside the frame: the element is anchored top/left, so
        // cap the offsets to leave room for its own width/height.
        wm.style.top = rand(4, 86).toFixed(2) + "%";
        wm.style.left = rand(3, 68).toFixed(2) + "%";
        const light = Math.random() < 0.5;
        wm.classList.toggle("o_wm_light", light);
        wm.classList.toggle("o_wm_dark", !light);
        return rand(0.28, 0.55).toFixed(2);
    };

    const show = () => {
        const targetOpacity = place();
        wm.style.opacity = targetOpacity;
        wrapper._wmTimer = setTimeout(hide, rand(2500, 6000));
    };

    const hide = () => {
        wm.style.opacity = "0";
        wrapper._wmTimer = setTimeout(show, rand(1200, 4500));
    };

    // Random initial delay so two people watching the same lesson never see
    // the watermark appear in sync.
    wrapper._wmTimer = setTimeout(show, rand(300, 2500));
}

/**
 * Persists the final position when the page is going away.
 *
 * fetch/XHR (and therefore Odoo's rpc()) are cancelled by the browser during
 * unload, so a normal call here is silently dropped and the student loses
 * everything watched since the last periodic save. sendBeacon is the only
 * transport browsers guarantee to deliver on the way out.
 */
function _saveBeacon(slideId, position, duration) {
    if (!slideId || !duration || !navigator.sendBeacon) return false;
    const payload = JSON.stringify({
        jsonrpc: "2.0",
        method: "call",
        params: { slide_id: slideId, position: position, duration: duration },
    });
    try {
        return navigator.sendBeacon(
            "/elearning/video/save_position",
            new Blob([payload], { type: "application/json" })
        );
    } catch (e) {
        return false;
    }
}

function _makeProgressTracker(slideId) {
    let lastSaved = 0;
    let marked = false;
    let lastSeconds = 0;
    let lastDuration = 0;

    const onProgress = (seconds, duration) => {
        if (!slideId || !duration || !isFinite(duration)) return;
        lastSeconds = seconds;
        lastDuration = duration;
        const now = Date.now();
        if (now - lastSaved > SAVE_EVERY_MS) {
            lastSaved = now;
            rpc("/elearning/video/save_position", {
                slide_id: slideId, position: seconds, duration: duration,
            }).catch(() => {});
        }
        if (!marked && seconds / duration >= COMPLETE_AT) {
            marked = true;
            rpc("/slides/slide/set_completed", { slide_id: slideId }).catch(() => {});
        }
    };

    /** Force a save now, ignoring the throttle. `unloading` picks the
     *  transport that survives page teardown. */
    const flush = (unloading) => {
        if (!slideId || !lastDuration) return;
        lastSaved = Date.now();
        if (unloading) {
            _saveBeacon(slideId, lastSeconds, lastDuration);
        } else {
            rpc("/elearning/video/save_position", {
                slide_id: slideId, position: lastSeconds, duration: lastDuration,
            }).catch(() => {});
        }
    };

    return { onProgress, flush };
}

/** Save on every way a viewer can leave: closing, navigating, or (on mobile)
 *  backgrounding the tab, where pagehide often never fires. */
function _bindFlushHandlers(wrapper, tracker) {
    const onHide = () => tracker.flush(true);
    const onVisibility = () => {
        if (document.visibilityState === "hidden") tracker.flush(true);
    };
    wrapper._pageHideHandler = onHide;
    wrapper._visibilityHandler = onVisibility;
    window.addEventListener("pagehide", onHide);
    document.addEventListener("visibilitychange", onVisibility);
}

function _bindFullscreenButton(wrapper) {
    const btn = wrapper.querySelector(".o_wslides_bunny_fs");
    if (!btn) return;
    btn.addEventListener("click", () => {
        // Fullscreen the WRAPPER, not the iframe, so the watermark overlay
        // stays on screen. Promoting the iframe itself would drop it.
        if (document.fullscreenElement) {
            document.exitFullscreen?.();
        } else {
            wrapper.requestFullscreen?.();
        }
    });
}

function _teardownWrapper(wrapper) {
    if (!wrapper) return;
    if (wrapper._wmTimer) {
        clearTimeout(wrapper._wmTimer);
        wrapper._wmTimer = null;
    }
    const video = wrapper.querySelector("video.o_wslides_external_video");
    if (video) {
        try { video.pause(); } catch (e) {}
        if (video._hlsInstance) {
            try { video._hlsInstance.destroy(); } catch (e) {}
            video._hlsInstance = null;
        }
        try {
            video.removeAttribute("src");
            video.load();
        } catch (e) {}
    }
    if (wrapper._plyrInstance) {
        try { wrapper._plyrInstance.destroy(); } catch (e) {}
        wrapper._plyrInstance = null;
    }
    if (wrapper._bunnyPlayer) {
        // player.js has no destroy(); dropping the reference and blanking the
        // iframe stops it streaming when we swap slides.
        const iframe = wrapper.querySelector("iframe");
        try { wrapper._bunnyPlayer.pause(); } catch (e) {}
        if (iframe) { try { iframe.src = "about:blank"; } catch (e) {} }
        wrapper._bunnyPlayer = null;
    }
    // Changing slide in fullscreen destroys the player without any unload
    // event, so flush here or the last stretch of watching is lost.
    if (wrapper._tracker) {
        wrapper._tracker.flush(false);
        wrapper._tracker = null;
    }
    if (wrapper._pageHideHandler) {
        window.removeEventListener("pagehide", wrapper._pageHideHandler);
        wrapper._pageHideHandler = null;
    }
    if (wrapper._visibilityHandler) {
        document.removeEventListener("visibilitychange", wrapper._visibilityHandler);
        wrapper._visibilityHandler = null;
    }
    wrapper._initialized = false;
}

/** HLS / MP4 / locally-hosted player (our own <video> element). */
function initExternalVideoWrapper(wrapper, slideId) {
    if (wrapper._initialized) return;
    wrapper._initialized = true;
    const video = wrapper.querySelector("video.o_wslides_external_video");
    if (!video) return;
    const url = wrapper.dataset.videoUrl;
    const kind = wrapper.dataset.videoKind || "hls";
    const watermarkText = wrapper.dataset.watermark || "";
    const resume = parseFloat(wrapper.dataset.resume || "0");
    if (!url) return;
    slideId = parseInt(slideId || wrapper.dataset.slideId || 0, 10) || false;

    _attachVideoSource(video, url, kind);
    const plyrInstance = _initPlyr(video);
    if (plyrInstance) wrapper._plyrInstance = plyrInstance;
    _startWatermark(wrapper, watermarkText);

    if (resume > 0) {
        const seekOnce = () => {
            try { video.currentTime = resume; } catch (e) {}
            video.removeEventListener("loadedmetadata", seekOnce);
        };
        video.addEventListener("loadedmetadata", seekOnce);
    }

    const tracker = _makeProgressTracker(slideId);
    wrapper._tracker = tracker;
    video.addEventListener("timeupdate", () => tracker.onProgress(video.currentTime, video.duration));
    // Extra save points: pausing and seeking are the moments a viewer is most
    // likely to wander off, and waiting up to 10s for the next periodic save
    // is exactly how progress gets lost.
    video.addEventListener("pause", () => tracker.flush(false));
    video.addEventListener("seeked", () => tracker.flush(false));

    wrapper.addEventListener("contextmenu", (e) => e.preventDefault());
    _bindFlushHandlers(wrapper, tracker);
}

/** Bunny Stream player (cross-origin iframe + player.js bridge). */
function initBunnyWrapper(wrapper, slideId) {
    if (wrapper._initialized) return;
    wrapper._initialized = true;
    const iframe = wrapper.querySelector("iframe.o_wslides_bunny_iframe, iframe");
    if (!iframe) return;
    const watermarkText = wrapper.dataset.watermark || "";
    const resume = parseFloat(wrapper.dataset.resume || "0");
    slideId = parseInt(slideId || wrapper.dataset.slideId || 0, 10) || false;

    _startWatermark(wrapper, watermarkText);
    _bindFullscreenButton(wrapper);
    wrapper.addEventListener("contextmenu", (e) => e.preventDefault());

    if (!window.playerjs) return; // watermark still shown; just no progress bridge
    const player = new window.playerjs.Player(iframe);
    wrapper._bunnyPlayer = player;
    const tracker = _makeProgressTracker(slideId);
    wrapper._tracker = tracker;
    _bindFlushHandlers(wrapper, tracker);

    player.on("ready", () => {
        if (resume > 0) {
            try { player.setCurrentTime(resume); } catch (e) {}
        }
        player.on("timeupdate", (data) => {
            if (!data) return;
            tracker.onProgress(data.seconds, data.duration);
        });
        player.on("pause", () => tracker.flush(false));
    });
}

window.__odooExternalVideoInit = initExternalVideoWrapper;

// Odoo 20.1 replaced website public widgets with Interactions:
// setup() instead of start(), no jQuery, registered in the
// "public.interactions" registry instead of publicWidget.registry.
export class WebsiteSlidesExternalVideo extends Interaction {
    static selector = ".o_wslides_external_video_wrapper";

    setup() {
        initExternalVideoWrapper(this.el);
    }

    destroy() {
        _teardownWrapper(this.el);
    }
}

export class WebsiteSlidesBunnyVideo extends Interaction {
    static selector = ".o_wslides_bunny_wrapper";

    setup() {
        initBunnyWrapper(this.el);
    }

    destroy() {
        _teardownWrapper(this.el);
    }
}

registry.category("public.interactions")
    .add("website_slides_external_video.external_video", WebsiteSlidesExternalVideo)
    .add("website_slides_external_video.bunny_video", WebsiteSlidesBunnyVideo);

patch(WebsiteSlidesFullscreen.prototype, {
    preprocessSlideData(slidesDataList) {
        const saved = new Map();
        slidesDataList.forEach((s, i) => {
            if (s.category === "video" && s.videoSourceType === "external") {
                saved.set(i, s.embedCode);
            }
        });
        const result = super.preprocessSlideData(slidesDataList);
        result.forEach((s, i) => {
            if (saved.has(i)) {
                s.embedCode = saved.get(i);
                s._autoSetDone = false;
            }
        });
        return result;
    },
    renderSlide() {
        const slide = this.slide;
        const contentEl = this.el.querySelector(".o_wslides_fs_content");
        // Always tear down any leftover player before swapping content.
        // $content.empty() removes DOM nodes but does not trigger the
        // public-widget destroy() lifecycle, so without this the previous
        // slide's Plyr/HLS/Bunny instance keeps streaming.
        contentEl && contentEl
            .querySelectorAll(".o_wslides_external_video_wrapper, .o_wslides_bunny_wrapper")
            .forEach((w) => _teardownWrapper(w));
        if (slide && slide.category === "video" && slide.videoSourceType === "external") {
            const tmp = document.createElement("div");
            tmp.style.width = "100%";
            tmp.style.height = "100%";
            tmp.innerHTML = slide.embedCode || "";
            // HLS / MP4 path: our wrapper with <video> + watermark
            const wrapper = tmp.querySelector(".o_wslides_external_video_wrapper");
            if (wrapper) {
                contentEl.replaceChildren();
                contentEl.appendChild(wrapper);
                initExternalVideoWrapper(wrapper, slide.id);
                return;
            }
            // Bunny path: our wrapper holding the iframe + watermark overlay
            const bunny = tmp.querySelector(".o_wslides_bunny_wrapper");
            if (bunny) {
                contentEl.replaceChildren();
                contentEl.appendChild(bunny);
                initBunnyWrapper(bunny, slide.id);
                return;
            }
            // Bare iframe (older saved embed code): inject it full-size so the
            // lesson still plays even without the watermark wrapper.
            const iframe = tmp.querySelector("iframe");
            if (iframe) {
                contentEl.replaceChildren();
                const wrap = document.createElement("div");
                wrap.style.cssText = "position:relative;width:100%;height:100%;background:#000;";
                iframe.style.width = "100%";
                iframe.style.height = "100%";
                wrap.appendChild(iframe);
                contentEl.appendChild(wrap);
                return;
            }
            // No external video markup found (e.g. quiz mode for this slide) —
            // let super handle rendering (quiz overlay, completion screen, etc.)
        }
        return super.renderSlide(...arguments);
    },
});
