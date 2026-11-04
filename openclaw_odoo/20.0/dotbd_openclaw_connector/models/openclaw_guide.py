from markupsafe import Markup, escape

from odoo import fields, models

from ..services.compat import get_param

GUIDE = """
<div class="o_openclaw_guide">
<h2>Connect OpenClaw to this Odoo</h2>
<p>OpenClaw talks to Odoo through MCP (Model Context Protocol). Odoo is the MCP server;
your OpenClaw gateway is the client. You only give OpenClaw the API URL and a token;
the agent does the rest within the rights you set here.</p>

<h3>1. Create a user for the bot</h3>
<ul>
  <li>Settings &gt; Users: create an internal user, e.g. <b>OpenClaw Bot</b>.</li>
  <li>Give it only the apps and rights the bot needs (e.g. Sales: User, Invoicing: Billing).
      <b>OpenClaw can never do more than this user.</b> Do not use the administrator.</li>
</ul>

<h3>2. Create a connection</h3>
<ul>
  <li>OpenClaw &gt; Connections &gt; New. Choose the run-as user, the companies and the mode:
    <ul>
      <li><b>Read Only</b>: search, read, totals, PDFs.</li>
      <li><b>Read and Write</b>: also create, change, press buttons, post in chatter.</li>
      <li><b>Full</b>: also delete.</li>
    </ul></li>
  <li><b>Custom Modules</b>: one access level (none / read / read and write / full) for the
      data of every non-Odoo module, including modules you install later. The run-as user
      still needs the rights of that module.</li>
  <li>Model access: <b>All models the user can access</b>, or <b>Only the models listed</b>
      in the Model Rules tab. A model rule can also hide fields, make fields read-only,
      add a filter (e.g. only this year's orders), limit buttons and ask for approval.</li>
</ul>

<h3>3. Generate the access token</h3>
<ul>
  <li>On the connection press <b>Generate Token</b>, choose how long it stays valid.</li>
  <li>The token is shown <b>once</b>. Odoo keeps only a fingerprint of it.</li>
  <li>With <b>One Client Only</b> ticked, the token locks to the first IP address that uses
      it. Another machine using the same token is refused and you get an alert.</li>
  <li>API URL: <code>%(url)s</code></li>
</ul>

<h3>4. Add Odoo to OpenClaw</h3>
<p>Either paste the chat message from the token window into your OpenClaw chat and let
the agent add it, or run on the OpenClaw server:</p>
<pre>openclaw mcp set %(server)s '{"url": "%(url)s", "transport": "streamable-http",
  "headers": {"Authorization": "Bearer &lt;token&gt;"}}'
openclaw mcp doctor %(server)s --probe</pre>
<p>Then ask the bot: <i>"Who are you in Odoo?"</i> - it should answer with the bot user.</p>
<p>Behind a reverse proxy (nginx, Cloudflare), start Odoo with <code>proxy_mode = True</code>,
otherwise every call seems to come from the proxy and the IP lock and allowed IPs see the
proxy's address.</p>
<p>If this server hosts several databases, set a <code>dbfilter</code>, or add the header
<code>X-Odoo-Database: %(db)s</code>.</p>

<h3>5. What OpenClaw learns when it connects</h3>
<p>At the moment it connects, OpenClaw receives a summary of its access, built live from the
run-as user and this connection: the user and its groups, the companies, the mode, the
custom-module level, the approvals, and the models it can change (create / write / delete).
Change the user's groups or the connection and the next connection sees the new rights.
The bot can ask again at any time with <code>odoo_whoami</code>.</p>

<h3>Security, layer by layer</h3>
<ol>
  <li>HTTPS, optional allowed IPs and allowed domains (Odoo looks up the domain's
      current IP), token locked to one client.</li>
  <li>Token stored only as a hash, expiry date, revoke at any time, locked for 15 minutes
      after 10 wrong tokens.</li>
  <li>Calls per minute limit.</li>
  <li>Runs as the chosen user: Odoo access rights, record rules and companies apply.</li>
  <li>Mode (read / write / full) and model list.</li>
  <li>Hidden and read-only fields; password, token and key fields are always hidden.</li>
  <li>Extra filters per model and a maximum number of records per call.</li>
  <li>Only action_* / button_* methods, or the exact list you allow.</li>
  <li>Approvals for deletes, bulk changes and chosen buttons (OpenClaw &gt; Approvals).</li>
  <li>Never reachable: users' passwords and API keys, system parameters, scheduled
      actions, access rules, modules, server actions, and this module's own settings.</li>
  <li>Every call is in the Audit Log, with old and new values of changes.</li>
  <li>Settings &gt; OpenClaw: <b>Switch Off OpenClaw</b> stops everything at once.</li>
</ol>

<h3>What the bot can do (MCP tools)</h3>
<table class="table table-sm">
<tr><td><code>odoo_whoami</code></td><td>Full access: user, groups, mode, rights per model</td></tr>
<tr><td><code>odoo_list_models</code> / <code>odoo_describe_model</code></td><td>Find models and fields</td></tr>
<tr><td><code>odoo_search</code> / <code>odoo_read</code> / <code>odoo_count</code></td><td>Read data</td></tr>
<tr><td><code>odoo_group_totals</code></td><td>Totals grouped by fields</td></tr>
<tr><td><code>odoo_create</code> / <code>odoo_write</code> / <code>odoo_delete</code></td><td>Change data</td></tr>
<tr><td><code>odoo_call_button</code></td><td>Press a button, e.g. confirm an order</td></tr>
<tr><td><code>odoo_post_message</code></td><td>Note or message in chatter</td></tr>
<tr><td><code>odoo_list_reports</code> / <code>odoo_report_pdf</code></td><td>PDF of invoices, quotations...</td></tr>
<tr><td><code>odoo_attachments</code></td><td>Files attached to a record</td></tr>
<tr><td><code>odoo_approval_status</code></td><td>Result of an approval request</td></tr>
</table>
</div>
"""


class OpenclawGuide(models.TransientModel):
    _name = 'openclaw.guide'
    _description = 'OpenClaw Setup Guide'

    content = fields.Html(compute='_compute_content', sanitize=False)

    def _compute_content(self):
        base = get_param(self.env, 'web.base.url', '').rstrip('/')
        db = self.env.cr.dbname
        server = self.env['openclaw.connection'].new({'name': 'x'})._server_name()
        html = GUIDE % {'url': escape(f"{base}/openclaw/mcp"), 'server': escape(server), 'db': escape(db)}
        for guide in self:
            guide.content = Markup(html)
