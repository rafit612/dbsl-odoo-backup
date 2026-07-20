/* global fbq */
/**
 * Meta Pixel + Conversions API — browser-side event tracker.
 *
 * ┌──────────────────────────┬──────────────────────────┬──────────────────┐
 * │  Event                   │ Trigger                  │ CAPI relay       │
 * ├──────────────────────────┼──────────────────────────┼──────────────────┤
 * │  PageView                │ every page (template)    │ /meta_pixel/event│
 * │  ViewContent (shop)      │ view_item_event          │ /meta_pixel/event│
 * │  ViewContent (content)   │ blog/event/slide page    │ /meta_pixel/event│
 * │  AddToCart               │ add_to_cart_event        │ /meta_pixel/event│
 * │  InitiateCheckout        │ /shop/checkout           │ /meta_pixel/event│
 * │  Purchase                │ /shop/confirmation       │ Python model     │
 * │  CompleteRegistration    │ signup form submit       │ Python model     │
 * └──────────────────────────┴──────────────────────────┴──────────────────┘
 *
 * Deduplication:
 *   Every fbq('track', ...) call receives {eventID: id}.
 *   The same id is sent to /meta_pixel/event so Facebook matches and
 *   deduplicates the browser + CAPI pair within the 48-hour window.
 *
 *   PageView:  event_id generated in template → window._fbPageViewId
 *   Purchase:  event_id = 'purchase_<orderId>' — matches payment_transaction.py
 *   CompleteRegistration: Python-only, no browser fbq (no dedup needed)
 */
(function () {
    'use strict';

    // ── utilities ─────────────────────────────────────────────────────────────

    function generateUUID() {
        return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (c) {
            var r = Math.random() * 16 | 0;
            return (c === 'x' ? r : (r & 0x3 | 0x8)).toString(16);
        });
    }

    function getFbclid() {
        try {
            return new URLSearchParams(window.location.search).get('fbclid') || null;
        } catch (e) {
            return null;
        }
    }

    function getMetaContent(attr, val) {
        var el = document.querySelector('meta[' + attr + '="' + val + '"]');
        return el ? (el.getAttribute('content') || '') : '';
    }

    function pushDataLayer(eventName, eventId, customData) {
        window.dataLayer = window.dataLayer || [];
        var snakeName = eventName.replace(/([A-Z])/g, function (m) { return '_' + m; })
                                 .toLowerCase().replace(/^_/, '');
        var entry = {event: 'fb_' + snakeName, fb_event_name: eventName, fb_event_id: eventId};
        if (customData) {
            Object.keys(customData).forEach(function (k) { entry['fb_' + k] = customData[k]; });
        }
        window.dataLayer.push(entry);
    }

    /**
     * Relay event to Odoo controller → Facebook CAPI.
     * Uses fetch() with XMLHttpRequest fallback for older browsers (Edge Legacy, IE).
     * keepalive is only set for Purchase (fires right before page navigation).
     */
    function sendCapi(eventName, eventId, customData, keepAlive) {
        var body = JSON.stringify({
            jsonrpc: '2.0',
            id: null,
            method: 'call',
            params: {
                event_name: eventName,
                event_id: eventId,
                event_source_url: window.location.href,
                custom_data: customData || null,
                fbclid: getFbclid(),
            },
        });

        try {
            if (typeof fetch === 'function') {
                var opts = {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: body,
                };
                if (keepAlive && 'keepalive' in new Request('')) { opts.keepalive = true; }
                fetch('/meta_pixel/event', opts).catch(function (err) {
                    if (typeof console !== 'undefined') { console.warn('[MetaPixel] CAPI relay failed:', err); }
                });
            } else {
                // XMLHttpRequest fallback for Edge Legacy / older browsers
                var xhr = new XMLHttpRequest();
                xhr.open('POST', '/meta_pixel/event', true);
                xhr.setRequestHeader('Content-Type', 'application/json');
                xhr.send(body);
            }
        } catch (e) {
            if (typeof console !== 'undefined') { console.warn('[MetaPixel] CAPI relay error:', e); }
        }
    }

    /**
     * Fire pixel + CAPI + dataLayer for one event.
     *
     * @param {string}  eventName
     * @param {object}  customData   — custom_data (nullable)
     * @param {string}  [eventId]    — if omitted a UUID is generated
     * @param {boolean} [skipCapi]   — true for Purchase (Python model handles CAPI)
     */
    function track(eventName, customData, eventId, skipCapi) {
        eventId = eventId || generateUUID();
        customData = customData || {};

        if (typeof fbq !== 'undefined') {
            fbq('track', eventName, customData, {eventID: eventId});
        }
        pushDataLayer(eventName, eventId, customData);
        if (!skipCapi) {
            // keepalive only for Purchase: fires on confirmation page before navigation
            sendCapi(eventName, eventId, customData, eventName === 'Purchase');
        }
    }

    // ── string helpers ────────────────────────────────────────────────────────

    function toStr(v) { return v !== null && v !== undefined ? String(v) : ''; }
    function toFloat(v) { return parseFloat(v) || 0; }
    function toInt(v) { return parseInt(v, 10) || 0; }

    // ── event handlers ────────────────────────────────────────────────────────

    function onViewItem(detail) {
        if (!detail) return;
        var customData = {
            content_ids: [toStr(detail.item_id)],
            content_name: detail.item_name || '',
            content_category: detail.item_category || '',
            content_type: 'product',
            value: toFloat(detail.price),
            currency: detail.currency || '',
        };
        track('ViewContent', customData);
    }

    function onAddToCart(items) {
        if (!items || !items.length) return;

        var currency = (items[0] || {}).currency || '';
        var value = items.reduce(function (sum, i) {
            return sum + (toFloat(i.price) * toInt(i.quantity || 1));
        }, 0);

        var customData = {
            content_ids: items.map(function (i) { return toStr(i.item_id); }),
            contents: items.map(function (i) {
                return {
                    id: toStr(i.item_id),
                    quantity: toInt(i.quantity || 1),
                    item_price: toFloat(i.price),
                    delivery_category: 'home_delivery',
                };
            }),
            content_type: 'product',
            value: value,
            currency: currency,
            num_items: items.length,
        };
        track('AddToCart', customData);
    }

    function onInitiateCheckout() {
        var badge = document.querySelector('.my_cart_quantity');
        var numItems = badge ? toInt(badge.textContent) : 0;
        var customData = numItems ? {num_items: numItems} : {};
        track('InitiateCheckout', customData);
    }

    function onPurchase(orderConfirmationEl) {
        var orderId = orderConfirmationEl.dataset.orderId || '';
        var info = {};
        try {
            info = JSON.parse(orderConfirmationEl.dataset.orderTrackingInfo || '{}');
        } catch (e) { /* proceed with defaults */ }

        var items = info.items || [];
        var customData = {
            value: toFloat(info.value),
            currency: info.currency || '',
            content_ids: items.map(function (i) { return toStr(i.item_id); }),
            contents: items.map(function (i) {
                return {
                    id: toStr(i.item_id),
                    quantity: toInt(i.quantity || 1),
                    item_price: toFloat(i.price),
                    delivery_category: 'home_delivery',
                };
            }),
            content_type: 'product',
            order_id: toStr(orderId),
            num_items: items.length,
        };

        // Deterministic event_id — must match 'purchase_<orderId>' in payment_transaction.py
        track('Purchase', customData, 'purchase_' + orderId, /* skipCapi */ true);
    }

    /**
     * ViewContent for every website page in the sitemap.
     *
     * Fires on ALL public website pages — homepage, about, contact, blog listing,
     * blog posts, event listing, event detail, slides, courses, forum, /web/login,
     * /web/signup, and any custom CMS page.
     *
     * Excluded:
     *   - Shop product pages (.oe_website_sale): already tracked via view_item_event
     *   - Odoo backend paths (/odoo/, /web/database/)
     *   - Cart/checkout/confirmation: have dedicated AddToCart/InitiateCheckout/Purchase events
     *
     * Data source: OpenGraph meta tags (og:title, og:type, og:image) — populated by
     * Odoo for all website pages including blog, event, product, and custom pages.
     */
    function onContentPageViewContent() {
        var path = window.location.pathname;

        // Shop product pages fire ViewContent via view_item_event — skip to avoid duplicate
        if (document.querySelector('.oe_website_sale')) return;

        // Skip cart / checkout / confirmation (dedicated events cover these)
        if (path.startsWith('/shop/cart') ||
            path.startsWith('/shop/checkout') ||
            path.startsWith('/shop/confirmation') ||
            path.startsWith('/shop/payment')) return;

        // Skip Odoo backend and database manager pages
        if (path.startsWith('/odoo/') ||
            path.startsWith('/web/database') ||
            path === '/web') return;

        var ogTitle = getMetaContent('property', 'og:title');
        var ogType  = getMetaContent('property', 'og:type') || 'website';
        var ogImage = getMetaContent('property', 'og:image');
        var title   = ogTitle || document.title || '';

        // Map OG type to Facebook content_type: use 'product' for product catalog pages,
        // 'article' for editorial/blog/event content, 'website' for listing/home pages.
        var contentType = 'website';
        if (ogType === 'article' || ogType === 'blog' ||
            document.querySelector('.o_wblog_post_page') ||
            document.querySelector('.o_wevent_event') ||
            document.querySelector('.o_wslides_slide_viewer')) {
            contentType = 'article';
        }

        var customData = {
            content_name: title,
            content_type: contentType,
            content_ids:  [window.location.href],
        };
        if (ogImage) {
            customData.content_image = ogImage;
        }
        track('ViewContent', customData);
    }

    /**
     * CompleteRegistration — fires when the signup form is submitted.
     * The Python model (_signup_create_user) also sends CAPI server-side
     * with full customer PII. The JS call fires fbq() for browser-side
     * tracking; Python handles CAPI independently (no shared event_id needed
     * since FB deduplicates by matching both browser+server for same pixel+event_name+id).
     *
     * Note: JS fires on submit regardless of validation success.
     * Python only fires after the user is actually created.
     */
    function onSignupPage() {
        var path = window.location.pathname;
        if (path !== '/web/signup') return;

        var form = document.querySelector('form.oe_signup_form') ||
                   document.querySelector('form[action*="signup"]');
        if (!form) return;

        form.addEventListener('submit', function () {
            var id = generateUUID();
            var nameField = form.querySelector('input[name="name"]');
            var customData = {status: true};
            if (nameField && nameField.value) {
                customData.content_name = nameField.value;
            }
            if (typeof fbq !== 'undefined') {
                fbq('track', 'CompleteRegistration', customData, {eventID: id});
            }
            pushDataLayer('CompleteRegistration', id, customData);
            // No sendCapi here — Python _signup_create_user handles CAPI with full PII
        }, {once: true});
    }

    // ── bootstrap ─────────────────────────────────────────────────────────────

    function init() {
        if (typeof fbq === 'undefined') return;

        var path = window.location.pathname;

        // PageView CAPI is fired server-side by meta.pixel.tracker during template rendering.
        // No JS relay needed — eliminates coverage gaps from slow/unreachable server windows.

        // 1. ViewContent for all website pages (blog, events, slides, CMS, homepage)
        onContentPageViewContent();

        // 2. CompleteRegistration on signup form submit
        onSignupPage();

        // 3. Shop / ecommerce events
        //    Odoo 17 fires view_item_event / add_to_cart_event with jQuery
        //    .trigger() (variant_mixin.js / website_sale.js), which never reaches
        //    native addEventListener — so bind through jQuery when available.
        //    The payload arrives as the handler's extra argument, not ev.detail.
        var container = document.querySelector('.oe_website_sale');

        if (container && typeof $ !== 'undefined') {
            $(document).on('view_item_event', function (ev, data) {
                onViewItem(data);
            });

            $(document).on('add_to_cart_event', function (ev, data) {
                onAddToCart(data ? [data] : []);
            });
        } else if (container) {
            // Fallback: native CustomEvent listeners (jQuery-less frontends)
            container.addEventListener('view_item_event', function (ev) {
                onViewItem(ev.detail);
            });
            container.addEventListener('add_to_cart_event', function (ev) {
                onAddToCart(ev.detail);
            });
        }

        if (path.startsWith('/shop/checkout')) {
            onInitiateCheckout();
        }

        // Odoo 17: <div class="oe_website_sale_tx_status" data-order-id="..." data-order-tracking-info="...">
        var orderConfirmation = document.querySelector('.oe_website_sale_tx_status') ||
                                document.querySelector('div[name="order_confirmation"]');
        if (orderConfirmation) {
            onPurchase(orderConfirmation);
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

}());
