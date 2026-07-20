# TODO.md — dotbd_pos_product_modifier (Odoo 17)
## Open — manual QA (needs a browser POS session)
- [ ] Open POS, tap a modifier product → popup shows add-ons with +/- counters
- [ ] Confirm → add-on lines appear with price suffix; cancel → nothing added
- [ ] Pay the order → backend pos.order.line rows carry pos_modifier_line_id
- [ ] Receipt shows add-on sub-lines with prices
