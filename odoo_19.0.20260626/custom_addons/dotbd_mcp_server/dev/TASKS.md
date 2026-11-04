# Tasks

## Done and verified on Odoo 19 (2026-11-01)

- [x] Module installs on Community 19 and on Enterprise 19 without `ai`
- [x] Latest tests, after the second audit (2026-11-02): 203 of 203 on Odoo 19, 212 of 212 on Odoo 20. The Enterprise 19 run predates AI Access
- [x] `dev/live_checks/security_check.py` on the final code, local only: 69 of 69 on each version. The tunnel checks last passed on 2026-11-01 (71 of 71) and need a rerun with the next tunnel
- [x] AI Access tab on the user form, driven in Chrome on both versions
- [x] Light user on Odoo 20 with a real key: stays light, reads, refused on create
- [x] Official MCP SDK 2.3.0: 33/33 live checks, API key in legacy, auto and 2026-07-28 modes, and the full OAuth flow (read-only 15 tools, write 21 tools)
- [x] Rate limit across 3 workers: limit 30, 90 parallel requests, exactly 30 allowed
- [x] All admin and user screens open in Chrome with no error dialog or console error
- [x] Key created on the profile screen works on MCP and is refused on Odoo's external API
- [x] Over public https through ngrok (2026-11-01): official SDK including OAuth, and the Claude Code CLI with an API key
- [x] Server side of the OAuth exchange using the real Claude Code, Claude.ai and ChatGPT metadata documents (`dev/live_checks/cimd_check.py`). This drives our endpoints by script; it is not those apps connecting.
- [x] Real Claude.ai custom connector (2026-11-01): detected OAuth and CIMD, browser login and consent, token scope `mcp:read`, correct answer. A filter on `state_id.name` was denied because `res.country.state` is not exposed, and Claude recovered by itself. With write scope (`mcp:read mcp:write`) it created and updated a contact and read it back. Asked to delete, Claude made no call; the same `delete_records` call sent directly was denied and logged.

## Not done yet

- [ ] **Planted prompt-injection test** with real Claude.ai and ChatGPT, results recorded in `dev/SECURITY_REVIEW.md`.

- [ ] **Real clients still untested:** ChatGPT, Claude Desktop, Cursor, VS Code, Gemini CLI, n8n.
- [ ] **`private_key_jwt`:** ChatGPT's metadata document declares it. We treat every metadata-document client as public and do not verify its signature, and we do not advertise this method. Redirect URI and PKCE still protect the code. Test real ChatGPT first, then decide whether to verify it.
- [ ] **Independent security review** (Phase 7). Only the author has reviewed this code, including the review of 2026-11-01.
- [ ] **Simple dashboard** (Phase 6 in the plan). Not built.
- [ ] Performance test on a large database
- [ ] Module update test from a real older version (only one version exists so far)
- [ ] Check crons after `-u` on a restored database
- [ ] Apps Store page (`static/description/index.html`, banner, screenshots)
- [ ] Translation template (`i18n/`), Bangla optional
- [ ] Set the price
- [ ] Commit, then copy to `dbsl_store` on branch 19.0
- [ ] Port to 20.0: built in `odoo_20.0+e.20260920/custom_addons/dotbd_mcp_server`, tests pass. Still to do: run on Community 20 without Enterprise addons, open the other screens in a browser, real-client test, `dbsl_store` branch 20.0

## After first release

- [ ] Approval queue. From that version, every delete needs approval, with no setting to skip it.
- [ ] Per-key limits on models, fields and filters
- [ ] Exports, dashboards, tool packs
- [ ] Decide on a CIMD allow-list (see ENTERPRISE_PLAN.md)
