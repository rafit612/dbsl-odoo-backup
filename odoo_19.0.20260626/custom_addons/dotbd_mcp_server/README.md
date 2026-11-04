# MCP Server for Odoo Community

Connects AI clients (Claude, ChatGPT, Cursor, VS Code, Gemini CLI, n8n) to Odoo through the Model Context Protocol. It runs inside Odoo, with no extra process.

- Every action runs as the connected Odoo user, so Odoo access rights and record rules always apply.
- Nothing is reachable by default: the server is off, no users are allowed, no models are exposed.
- Supports MCP 2025-06-18, 2025-11-25 and 2026-07-28.
- Login by MCP-only API key, or OAuth 2.1 with read-only as the default.
- Works with several Odoo workers. Rate limits and the audit log are stored in the database.

Setup steps are in [docs/HOW_TO_USE.md](docs/HOW_TO_USE.md). Security rules are in [SECURITY.md](SECURITY.md).

Server URL: `https://your-odoo/dotbd/mcp`

Requires Odoo 19.0. Tested on Community, and on Enterprise without the `ai` module. License: OPL-1.
