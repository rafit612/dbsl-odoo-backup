/**
 * TikTok Pixel browser-side event tracking — Odoo 19 compatible.
 *
 * Events tracked:
 *   PageView           — every page (QWeb template + EAPI background thread)
 *   ViewContent        — product detail page (DOM detection) + event page (.o_wevent_event_main)
 *   AddToCart          — Odoo 19 add_to_cart_event on .oe_website_sale
 *   InitiateCheckout   — /shop/checkout or /shop/address URL
 *   AddPaymentInfo     — /shop/payment URL
 *   Purchase           — confirmation page via _ttPurchaseData
 *   CompleteRegistration — event registration confirmation page (.o_wereg_confirmed)
 *   Search             — .o_searchbar_form submit
 *   AddToWishlist      — .o_add_wishlist / .o_add_wishlist_dyn click
 *   Subscribe          — .js_subscribe newsletter (.js_subscribed_wrap visible)
 *   Contact            — s_website_form with model mail.mail or crm.lead
 *   SubmitForm         — s_website_form generic (model sale.order, group.model, etc.)
 *   SubmitApplication  — s_website_form with model hr.applicant
 *
 * Configuration via window._ttPixelConfig (set in tiktok_pixel_template.xml):
 *   { pixelId, pageViewEventId, currency }
 */

'use strict';

// ── Debug logging ─────────────────────────────────────────────────────────────
function _ttLog(level, msg, data) {
    if (!window.console || !console[level]) return;
    if (data !== undefined) console[level]('[TikTok Pixel]', msg, data);
    else console[level]('[TikTok Pixel]', msg);
}

// Strip null/undefined/empty-string/empty-array from props so TikTok doesn't
// reject events for "missing" parameters that we sent as empty.
function _ttCleanProps(props) {
    if (!props || typeof props !== 'object') return {};
    var out = {};
    for (var k in props) {
        var v = props[k];
        if (v === null || v === undefined || v === '') continue;
        if (Array.isArray(v) && v.length === 0) continue;
        out[k] = v;
    }
    return out;
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function generateUUID() {
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (c) {
        var r = Math.random() * 16 | 0;
        return (c === 'x' ? r : (r & 0x3 | 0x8)).toString(16);
    });
}

function getCookie(name) {
    var value = '; ' + document.cookie;
    var parts = value.split('; ' + name + '=');
    if (parts.length === 2) return parts.pop().split(';').shift();
    return '';
}

function getTtclidFromUrl() {
    try {
        return new URLSearchParams(window.location.search).get('ttclid') || '';
    } catch (e) { return ''; }
}

function relayToEapi(eventName, eventId, properties) {
    var config = window._ttPixelConfig;
    if (!config || !config.pixelId) return;
    var ttclid = getCookie('ttclid') || getTtclidFromUrl() || '';
    fetch('/tiktok_pixel/event', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            jsonrpc: '2.0', id: 1, method: 'call',
            params: {
                event_name: eventName,
                event_id: eventId,
                page_url: window.location.href,
                page_referrer: document.referrer || '',
                properties: properties || null,
                ttclid: ttclid || null,
            },
        }),
        keepalive: true,
    }).catch(function () {});
}

function fireEvent(eventName, props) {
    var eventId = generateUUID();
    var clean = _ttCleanProps(props);
    _ttLog('log', 'fire ' + eventName, { event_id: eventId, props: clean });
    ttq.track(eventName, clean, { event_id: eventId });
    relayToEapi(eventName, eventId, Object.keys(clean).length ? clean : null);
}

// ── Advanced Matching helpers ─────────────────────────────────────────────────
// Hash PII client-side (SHA-256) before passing to ttq.identify().
// crypto.subtle is only available on HTTPS (secure context) — degrades gracefully.

function sha256Hex(str) {
    if (!str || !window.crypto || !window.crypto.subtle) return Promise.resolve('');
    return window.crypto.subtle.digest('SHA-256', new TextEncoder().encode(str))
        .then(function (buf) {
            return Array.from(new Uint8Array(buf))
                .map(function (b) { return b.toString(16).padStart(2, '0'); })
                .join('');
        })
        .catch(function () { return ''; });
}

function identifyFromPii(email, phone) {
    if (!email && !phone) return Promise.resolve();
    var identity = {}, promises = [];
    if (email) {
        promises.push(
            sha256Hex(email.trim().toLowerCase())
                .then(function (h) { if (h) identity.email = h; })
        );
    }
    if (phone) {
        var cleaned = phone.replace(/[^\d+]/g, '');
        if (cleaned && !cleaned.startsWith('+')) cleaned = '+' + cleaned;
        if (cleaned) {
            promises.push(
                sha256Hex(cleaned)
                    .then(function (h) { if (h) identity.phone_number = h; })
            );
        }
    }
    return Promise.all(promises).then(function () {
        if (Object.keys(identity).length) ttq.identify(identity);
    });
}

function identifyFromFormEl(formEl) {
    var emailEl = formEl.querySelector(
        'input[name="email_from"], input[name="email"], input[type="email"]'
    );
    var phoneEl = formEl.querySelector(
        'input[name="partner_phone"], input[name="phone"], input[name="mobile"], input[type="tel"]'
    );
    return identifyFromPii(
        emailEl ? emailEl.value : '',
        phoneEl ? phoneEl.value : ''
    );
}

// ── Initialisation ────────────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', function () {
    var config = window._ttPixelConfig;
    if (!config || !config.pixelId) {
        _ttLog('warn', 'no _ttPixelConfig.pixelId — skipping all events');
        return;
    }
    if (typeof ttq === 'undefined') {
        _ttLog('warn', 'ttq is undefined — pixel SDK failed to init');
        return;
    }
    _ttLog('log', 'initialized', {
        pixelId: config.pixelId,
        currency: config.currency || '(empty)',
        pageViewEventId: config.pageViewEventId,
        pageContentId: config.pageContentId || '(empty)',
    });

    var currency = config.currency || '';
    var path = window.location.pathname;

    // Page-level content as resolved by the SERVER (get_page_content() in
    // tiktok_pixel_tracker.py). Server is the single source of truth: if it
    // says this page has no content_id (homepage, listings, generic CMS),
    // the browser also omits content_id. This way browser ↔ server EAPI
    // ALWAYS match on every event for the same page.
    //   - Returns {content_id, content_type, content_name} on detail pages
    //   - Returns null on generic pages → callers must omit contents[]
    function _ttPageContent() {
        var cid = (config.pageContentId && String(config.pageContentId).trim()) || '';
        if (!cid) return null;
        return {
            content_id: cid,
            content_type: 'product',
            content_name: (config.pageContentName && String(config.pageContentName).trim()) || cid,
        };
    }

    // ── PageView ──────────────────────────────────────────────────────────────
    // QWeb template already called ttq.page() with pageViewEventId.
    // Server fired EAPI PageView in background thread. Nothing to do here.

    // ── ViewContent ───────────────────────────────────────────────────────────
    // view_item_event only fires when Google Analytics is configured — use DOM.
    //
    // STRICT GUARDS so ViewContent only fires on actual product/course DETAIL pages:
    //   1. URL must not be a known listing route (/shop, /slides, /event, /products
    //      and category pages like /shop/category/<slug>) — listings render multiple
    //      product cards with their own hidden inputs, which would otherwise cause
    //      a misleading ViewContent for the first card.
    //   2. Page must have a detail-page marker (product detail container, eLearning
    //      course/slide main container).
    //   3. The resolved product ID must be non-empty and non-zero.
    var isListingPath = (function () {
        if (path === '/shop' || path === '/shop/') return true;
        if (path === '/slides' || path === '/slides/') return true;
        if (path === '/event' || path === '/event/') return true;
        if (path === '/products' || path === '/products/') return true;
        if (path.indexOf('/shop/category/') === 0) return true;
        if (path.indexOf('/event/category/') === 0) return true;
        if (path.indexOf('/event/tag/') === 0) return true;
        if (path === '/' || path === '') return true;  // homepage is never a detail
        return false;
    })();
    // Detail-page markers verified against Odoo 19 source:
    //   #product_details                 — website_sale product detail (templates.xml:2062)
    //   #o_wsale_product_details_content — website_sale product detail inner (templates.xml:2065)
    //   .o_wslides_course_main           — website_slides course/channel detail (course.xml:167)
    //   .o_wslides_lesson_main           — website_slides individual lesson (lesson.xml:49)
    var detailMarker = document.querySelector(
        '#product_details, #o_wsale_product_details_content, ' +
        '.o_wslides_course_main, .o_wslides_lesson_main, ' +
        '.o_wslides_channel_main'
    );
    var productInput = document.querySelector('input[name="product_template_id"]') ||
                       document.querySelector('.js_product input[name="product_id"]');
    var productId = productInput ? String(productInput.value || '') : '';
    // Free courses / channels render .o_wslides_course_main without a product input.
    // Fall back to the course slug from the URL so ViewContent still gets a real
    // content_id (matching the server-side PageView content_id derived the same way).
    var isCoursePage = !!document.querySelector(
        '.o_wslides_course_main, .o_wslides_lesson_main, .o_wslides_channel_main'
    );
    if (!productId && isCoursePage && path.indexOf('/slides/') !== -1) {
        var slidesTail = path.split('/slides/')[1] || '';
        productId = (slidesTail.split('/')[0] || '').split('?')[0] || '';
        _ttLog('log', 'ViewContent — course slug fallback', { content_id: productId });
    }
    if (isListingPath) {
        _ttLog('log', 'skip ViewContent — listing route', path);
    } else if (!detailMarker) {
        _ttLog('log', 'skip ViewContent — no detail marker', path);
    } else if (!productId || productId === '0') {
        _ttLog('log', 'skip ViewContent — no valid content_id', { productId: productId });
    } else {
        var productName = '';
        var h1 = document.querySelector(
            'h1.product_name, h1[itemprop="name"], .js_product h1, ' +
            '.o_wslides_course_main h1, .o_wslides_lesson_main h1, ' +
            '.o_wslides_channel_main h1, ' +
            '#product_details h1, #o_wsale_product_details_content h1'
        ) || document.querySelector('main h1, article h1');
        if (h1) productName = h1.textContent.trim();

        var priceEl = document.querySelector(
            '.oe_price .oe_currency_value, .product_price .oe_currency_value, [itemprop="price"]'
        );
        var price = priceEl ? (parseFloat(priceEl.textContent.replace(/[^\d.]/g, '')) || 0) : 0;

        // Capture content_category from breadcrumb or category meta tag
        var catEl = document.querySelector(
            '.breadcrumb-item:nth-last-child(2) a, ' +
            '[itemprop="category"], ' +
            '.o_wsale_category_nav .active, ' +
            'meta[property="product:category"]'
        );
        var contentCategory = catEl
            ? (catEl.getAttribute('content') || catEl.textContent || '').trim()
            : '';

        // Omit value when 0 — TikTok validates value > 0 for VSA + ROAS.
        // Free courses / events would otherwise trigger "Purchase value is invalid".
        var vcItem = {
            content_id: productId,
            content_type: 'product',
            content_name: productName,
            quantity: 1,
        };
        if (contentCategory) vcItem.content_category = contentCategory;
        if (price > 0) vcItem.price = price;

        var vcProps = {
            content_id: productId,
            content_type: 'product',
            content_name: productName,
            contents: [vcItem],
            content_ids: [productId],
            currency: currency,
        };
        if (price > 0) vcProps.value = price;
        if (contentCategory) vcProps.content_category = contentCategory;
        fireEvent('ViewContent', vcProps);
    }

    // ── ViewContent (event page) ──────────────────────────────────────────────
    // Only fire on actual event detail pages (/event/<slug>) — not on the
    // homepage or events list. In Odoo 19, the event detail page renders
    // <section id="o_wevent_event_main"> (an ID, not a class).
    var eventMain = document.querySelector('#o_wevent_event_main');
    if (eventMain && !productInput && path.indexOf('/event/') !== -1) {
        var eventTitle = '';
        // Odoo 19 event register page uses <h2 itemprop="name">, not h1
        var h1ev = document.querySelector(
            '#o_wevent_event_main h1, ' +
            'h2[itemprop="name"], h1[itemprop="name"], ' +
            '#o_wevent_event_main_cover_content h1, ' +
            '#o_wevent_event_main_cover_content h2'
        );
        if (h1ev) eventTitle = h1ev.textContent.trim();
        // Extract slug from URL: /event/<slug>/... → use slug as content_id
        var eventContentId = (path.split('/event/')[1] || '').split('/')[0] || '';
        if (eventContentId) {
            fireEvent('ViewContent', {
                contents: [{ content_id: eventContentId, content_type: 'product', content_name: eventTitle }],
                content_ids: [eventContentId],
                currency: currency,
            });
        }
    }

    // ── Event registration PII capture ────────────────────────────────────────
    // #attendee_registration does a native form.submit() — page redirects.
    // Capture email/phone into sessionStorage before the redirect so the
    // confirmation page (.o_wereg_confirmed) can call ttq.identify() first.
    // Odoo event attendee fields are named like "1-email", "1-phone".
    document.addEventListener('submit', function (e) {
        var form = e.target;
        if (form.id !== 'attendee_registration') return;
        var emailEl = form.querySelector('input[name$="-email"], input[type="email"]');
        var phoneEl = form.querySelector('input[name$="-phone"], input[name$="-mobile"], input[type="tel"]');
        var em = emailEl ? emailEl.value.trim() : '';
        var ph = phoneEl ? phoneEl.value.trim() : '';
        if (em || ph) {
            try { sessionStorage.setItem('_tt_reg_pii', JSON.stringify({ email: em, phone: ph })); } catch (err) {}
        }
    }, true);

    // ── CompleteRegistration (event registration confirmation page) ───────────
    // website_event: after attendee_registration form POSTs natively, Odoo
    // redirects to the confirmation page which renders .o_wereg_confirmed.
    // PII stored in sessionStorage is used here for ttq.identify() before firing.
    if (document.querySelector('.o_wereg_confirmed')) {
        var regPii = null;
        try { regPii = JSON.parse(sessionStorage.getItem('_tt_reg_pii') || 'null'); } catch (err) {}
        try { sessionStorage.removeItem('_tt_reg_pii'); } catch (err) {}

        // Build contents from the event registration page so the event matches
        // TikTok's CompleteRegistration spec (contents/value/currency).
        // Event slug is in the referrer/path: /event/<slug>/register → /event/<slug>
        var regContentId = '';
        try {
            var refPath = document.referrer ? new URL(document.referrer).pathname : '';
            var src = refPath.indexOf('/event/') !== -1 ? refPath : path;
            regContentId = (src.split('/event/')[1] || '').split('/')[0] || '';
        } catch (e) {}
        var regH1 = document.querySelector(
            '.o_wereg_confirmed h1, .o_wereg_confirmed h2, ' +
            '#o_wevent_event_main h1, h1[itemprop="name"]'
        );
        var regProps = {
            currency: currency,
        };
        if (regContentId) {
            regProps.contents = [{
                content_id: regContentId,
                content_type: 'product',
                content_name: regH1 ? regH1.textContent.trim() : '',
            }];
        } else {
            // Fallback: server-resolved page content (e.g. /event/<slug>).
            // If server returned null, leave contents off — matches server EAPI.
            var regPC = _ttPageContent();
            if (regPC) regProps.contents = [regPC];
        }

        if (regPii && (regPii.email || regPii.phone)) {
            identifyFromPii(regPii.email || '', regPii.phone || '').then(function () {
                fireEvent('CompleteRegistration', regProps);
            }, function () {
                fireEvent('CompleteRegistration', regProps);
            });
        } else {
            fireEvent('CompleteRegistration', regProps);
        }
    }

    // ── Cart cache helper (read snapshot stored by AddToCart) ─────────────────
    function _ttReadCart() {
        try {
            var raw = sessionStorage.getItem('_tt_cart');
            if (!raw) return null;
            var parsed = JSON.parse(raw);
            return parsed && parsed.contents && parsed.contents.length ? parsed : null;
        } catch (e) { return null; }
    }

    // Read cart items from the Odoo 19 cart/checkout/payment page DOM as a
    // fallback when sessionStorage is empty (e.g., user came in via login
    // redirect, opened a new tab, or cleared session). Selectors verified
    // against Odoo 19 source — website_sale/views/templates.xml:
    //   .o_cart_product (line 2883)
    //   data-product-id attribute (lines 2884, 3015, 3043, 3286, 3357)
    //   .oe_currency_value (price spans, monetary widget)
    function _ttReadCartFromDom() {
        var items = [];
        var seen = {};
        var rows = document.querySelectorAll(
            '.o_cart_product[data-product-id], ' +
            'tr[data-product-id], ' +
            'div[data-product-id]'
        );
        rows.forEach(function (row) {
            var pid = row.dataset.productId || row.getAttribute('data-product-id') || '';
            if (!pid || seen[pid]) return;
            seen[pid] = true;
            var nameEl = row.querySelector('h5, h6, .o_cart_product_name, a[href*="/shop/"]');
            var qtyEl = row.querySelector('input.css_quantity, input[name*="quantity"]');
            var priceEl = row.querySelector('.oe_currency_value');
            var qty = qtyEl ? (parseInt(qtyEl.value, 10) || 1) : 1;
            var price = priceEl ? (parseFloat(priceEl.textContent.replace(/[^\d.]/g, '')) || 0) : 0;
            var item = {
                content_id: String(pid),
                content_type: 'product',
                content_name: nameEl ? nameEl.textContent.trim().replace(/\s+/g, ' ').substring(0, 200) : '',
                quantity: qty,
            };
            if (price > 0) item.price = price;
            items.push(item);
        });
        return items;
    }

    function _ttReadCartTotalFromDom() {
        var totalEl = document.querySelector(
            '#order_total .oe_currency_value, ' +
            '#order_total_total .oe_currency_value, ' +
            '[name="website_sale_total"] .oe_currency_value'
        );
        return totalEl ? (parseFloat(totalEl.textContent.replace(/[^\d.]/g, '')) || 0) : 0;
    }

    // Get cart for funnel events — sessionStorage first, then DOM fallback.
    function _ttGetFunnelCart() {
        var cart = _ttReadCart();
        if (cart) return cart;
        var domItems = _ttReadCartFromDom();
        if (!domItems.length) return null;
        var total = _ttReadCartTotalFromDom() ||
            domItems.reduce(function (s, i) { return s + (i.price || 0) * (i.quantity || 1); }, 0);
        var cfg = window._ttPixelConfig || {};
        return {
            contents: domItems,
            value: total,
            currency: cfg.currency || '',
        };
    }

    // Build funnel-event props from cart (sessionStorage → DOM fallback).
    // If no cart found anywhere, skip the event entirely — firing it without
    // contents/value triggers TikTok validation warnings and isn't useful for ROAS.
    function _ttFunnelProps() {
        var cart = _ttGetFunnelCart();
        if (!cart || !cart.contents.length) return null;
        var props = {
            contents: cart.contents,
            currency: cart.currency || currency,
        };
        if (cart.value > 0) props.value = cart.value;
        return props;
    }

    // ── InitiateCheckout ──────────────────────────────────────────────────────
    if (path.indexOf('/shop/checkout') !== -1 || path.indexOf('/shop/address') !== -1) {
        var icProps = _ttFunnelProps();
        if (icProps) {
            fireEvent('InitiateCheckout', icProps);
        } else {
            _ttLog('log', 'skip InitiateCheckout — no cart data');
        }
    }

    // ── AddPaymentInfo ────────────────────────────────────────────────────────
    // Fires when user reaches the payment page (/shop/payment)
    if (path.indexOf('/shop/payment') !== -1) {
        var apiProps = _ttFunnelProps();
        if (apiProps) {
            fireEvent('AddPaymentInfo', apiProps);
        } else {
            _ttLog('log', 'skip AddPaymentInfo — no cart data');
        }

        // ── PlaceAnOrder ──────────────────────────────────────────────────────
        // Fire when user clicks the pay/submit button on /shop/payment.
        // Odoo 19 payment submit: button[name="o_payment_submit_button"] or
        // form.o_payment_form submit.
        document.addEventListener('click', function (e) {
            var btn = e.target.closest(
                'button[name="o_payment_submit_button"], ' +
                '.o_payment_submit_button, ' +
                'button[type="submit"].btn-primary'
            );
            if (!btn) return;
            var poProps = _ttFunnelProps();
            if (poProps) fireEvent('PlaceAnOrder', poProps);
        }, { once: true });
    }

    // ── Purchase (confirmation page) ──────────────────────────────────────────
    // Server fires EAPI Purchase via _post_process(). Browser uses same event_id.
    if (window._ttPurchaseData) {
        var pd = window._ttPurchaseData;
        var purchaseId = pd.event_id;
        ttq.track('Purchase', {
            contents: (pd.contents || []).map(function (c) {
                return { content_id: c.content_id, content_type: 'product', content_name: c.content_name, price: c.price, quantity: c.quantity };
            }),
            content_ids: (pd.contents || []).map(function (c) { return c.content_id; }),
            value: pd.value,
            currency: pd.currency,
            order_id: pd.order_id,
        }, { event_id: purchaseId });
        // No relay — server already sent EAPI Purchase via _post_process()
    }

    // ── AddToCart ─────────────────────────────────────────────────────────────
    // Odoo 19: CartService._trackProducts() dispatches 'add_to_cart_event' on
    // .oe_website_sale WITHOUT bubbling. Event detail is an array of items:
    //   { item_id, item_name, item_category, currency, price, discount, quantity }
    var saleRoot = document.querySelector('.oe_website_sale');
    if (saleRoot) {
        saleRoot.addEventListener('add_to_cart_event', function (e) {
            var items = e.detail || [];
            if (!items.length) return;
            var contents = [], content_ids = [], totalValue = 0, evCurrency = currency;
            for (var i = 0; i < items.length; i++) {
                var item = items[i];
                var pid = String(item.item_id || '');
                var qty = item.quantity || 1;
                var unitPrice = item.price || 0;
                if (!evCurrency && item.currency) evCurrency = item.currency;
                content_ids.push(pid);
                var cartItem = {
                    content_id: pid,
                    content_type: 'product',
                    content_name: item.item_name || '',
                    quantity: qty,
                };
                if (unitPrice > 0) cartItem.price = unitPrice;
                if (item.item_category) cartItem.content_category = item.item_category;
                contents.push(cartItem);
                totalValue += unitPrice * qty;
            }
            fireEvent('AddToCart', {
                contents: contents,
                content_ids: content_ids,
                value: totalValue,
                currency: evCurrency,
            });
            // Persist cart snapshot so InitiateCheckout / AddPaymentInfo /
            // PlaceAnOrder can include `contents` + `value` per TikTok spec.
            try {
                sessionStorage.setItem('_tt_cart', JSON.stringify({
                    contents: contents,
                    value: totalValue,
                    currency: evCurrency,
                }));
            } catch (err) {}
        });
    }

    // ── Search ────────────────────────────────────────────────────────────────
    // Odoo search bars use .o_searchbar_form and input.search-query (name="search").
    // Shop search uses input.search-query inside .o_wsale_products_searchbar_form.
    document.addEventListener('submit', function (e) {
        var form = e.target;
        if (!form.classList.contains('o_searchbar_form') &&
            !form.classList.contains('o_wsale_products_searchbar_form')) return;
        var input = form.querySelector('input.search-query, input[name="search"]');
        var query = input ? input.value.trim() : '';
        if (!query) return; // skip empty searches — no useful signal
        var searchPC = _ttPageContent();
        var searchProps = {
            search_string: query,
            currency: currency,
        };
        if (searchPC) searchProps.contents = [searchPC];
        fireEvent('Search', searchProps);
    }, true); // capture so we run regardless of Odoo's handler

    // ── AddToWishlist ─────────────────────────────────────────────────────────
    // Wishlist button selector from website_sale_wishlist/interactions/add_product_to_wishlist_button.js
    // data-product-id is set on .o_add_wishlist_dyn; for .o_add_wishlist read from form.
    document.addEventListener('click', function (e) {
        var btn = e.target.closest('.o_add_wishlist, .o_add_wishlist_dyn');
        if (!btn) return;
        var productId = btn.dataset.productId || '';
        if (!productId) {
            var form = btn.closest('form');
            if (form) {
                var pidInput = form.querySelector('input[name="product_id"]');
                if (pidInput) productId = pidInput.value;
            }
        }
        if (!productId) return; // skip if no valid product — avoids empty content_id
        // Find the product name + price from the surrounding card or page
        var card = btn.closest('.oe_product, .product, .o_product_image, .js_product') ||
                   btn.closest('article, li, div');
        var nameEl = card && card.querySelector(
            'h1, h2, h3, h4, h5, h6, .product_name, [itemprop="name"]'
        );
        var priceEl2 = card && card.querySelector(
            '.oe_price .oe_currency_value, .product_price .oe_currency_value, [itemprop="price"]'
        );
        var wlPrice = priceEl2 ? (parseFloat(priceEl2.textContent.replace(/[^\d.]/g, '')) || 0) : 0;
        fireEvent('AddToWishlist', {
            contents: [{
                content_id: String(productId),
                content_type: 'product',
                content_name: nameEl ? nameEl.textContent.trim() : '',
                price: wlPrice || undefined,
                quantity: 1,
            }],
            value: wlPrice || undefined,  // omitted by _ttCleanProps when 0/falsy
            currency: currency,
        });
    });

    // ── Subscribe (newsletter popup / inline) ─────────────────────────────────
    // subscribe.js hides .js_subscribe_wrap and shows .js_subscribed_wrap on success.
    // We observe .js_subscribed_wrap losing its d-none class as the success signal.
    document.querySelectorAll('.js_subscribe').forEach(function (subscribeEl) {
        var thankEl = subscribeEl.querySelector('.js_subscribed_wrap');
        if (!thankEl) return;
        new MutationObserver(function (mutations, obs) {
            for (var i = 0; i < mutations.length; i++) {
                if (!thankEl.classList.contains('d-none')) {
                    // Capture the email from the subscribe form for Advanced Matching,
                    // then fire with page-level content so TikTok has a non-empty content_id.
                    var subEmailEl = subscribeEl.querySelector('input[type="email"], input[name="email"]');
                    var subEmail = subEmailEl ? subEmailEl.value : '';
                    var subPC = _ttPageContent();
                    var subProps = { currency: currency };
                    if (subPC) subProps.contents = [subPC];
                    identifyFromPii(subEmail, '').then(function () {
                        fireEvent('Subscribe', subProps);
                    }, function () {
                        fireEvent('Subscribe', subProps);
                    });
                    obs.disconnect();
                    return;
                }
            }
        }).observe(thankEl, { attributes: true, attributeFilter: ['class'] });
    });

    // ── Contact / SubmitForm / SubmitApplication (s_website_form) ────────────
    // form.js sets d-none on the form element when send() succeeds.
    // Model names from Odoo source:
    //   mail.mail       → email/contact form   → TikTok: Contact
    //   crm.lead        → lead form             → TikTok: Contact
    //   mailing.contact → newsletter opt-in     → TikTok: Subscribe
    //   hr.applicant    → job application       → TikTok: SubmitApplication
    //   sale.order      → order form            → TikTok: SubmitForm
    //   (others)                                → TikTok: SubmitForm
    document.querySelectorAll('.s_website_form form, form.s_website_form').forEach(function (formEl) {
        var model = formEl.dataset.model_name || '';
        var tiktokEvent =
            (model === 'mail.mail' || model === 'crm.lead') ? 'Contact' :
            (model === 'hr.applicant')                       ? 'SubmitApplication' :
            (model === 'mailing.contact')                    ? 'Subscribe' :
                                                               'SubmitForm';

        new MutationObserver(function (mutations, obs) {
            for (var i = 0; i < mutations.length; i++) {
                if (formEl.classList.contains('d-none')) {
                    obs.disconnect();
                    // Read email/phone from form fields (still in DOM, just hidden),
                    // hash and call ttq.identify() before firing so TikTok can
                    // match anonymous users who just filled out the form.
                    var formPC = _ttPageContent();
                    var formProps = { currency: currency };
                    if (formPC) formProps.contents = [formPC];
                    identifyFromFormEl(formEl).then(function () {
                        fireEvent(tiktokEvent, formProps);
                    }, function () {
                        fireEvent(tiktokEvent, formProps);
                    });
                    return;
                }
            }
        }).observe(formEl, { attributes: true, attributeFilter: ['class'] });
    });
});
