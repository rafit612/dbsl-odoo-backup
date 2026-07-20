# TODO.md — messenger (Odoo 15)
## Done (2026-07-16) — see PLAN.md for the port steps
## Open — manual QA (needs a real Facebook App + page tokens)
- [ ] Webhook GET verify + POST message → channel auto-created in Discuss
- [ ] Outgoing reply from Discuss → delivered to Messenger (queue + direct)
- [ ] Instagram Direct flow (instagram.setup) end-to-end
- [ ] High-volume: queue cron under load (process_pending_queue)
- [ ] OAuth flow (controllers/oauth.py) with real app credentials
