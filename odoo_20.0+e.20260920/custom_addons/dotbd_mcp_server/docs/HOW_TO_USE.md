# How to use

## 1. Set up

1. Install the module.
2. Open **MCP Server > Configuration > Setup Wizard**. Choose a preset and the users who may connect, then click Apply. Every model starts read-only.
3. Open **Configuration > Connect and Test** and fix any warning it shows. On https, set the system parameter `web.base.url.freeze` to `True`, or an administrator logging in from another address will break OAuth.

## 2. Connect a client

**Claude.ai or ChatGPT:** add a custom connector with your Server URL, then log in to Odoo when asked. Leave "Also allow creating and changing data" off unless you need it. These clients connect from the internet, so Odoo needs public https.

**Claude Code, Cursor, VS Code and other local clients:** create a key from **My Profile > Security > New MCP Key**. The key is shown only once. Then use the command shown on Connect and Test:

```
claude mcp add --transport http odoo https://your-odoo/dotbd/mcp --header "Authorization: Bearer YOUR_MCP_KEY"
```

If several databases are visible on your server, set `dbfilter`, or send the `X-Odoo-Database` header.

## 3. Choose what the AI may do

Under **Configuration > Exposed Models**, open a model to set:

- **The AI may:** read, create, update, delete, call methods.
- **Fields:** all except sensitive ones, all except a list, or only a list.
- **Description:** tell the AI what this model is for.

To change a one2many field, such as the lines of an order, the AI needs update on the child model too, and delete if removing a line would delete it. Otherwise it gets a clear refusal.

Messages: the AI can post internal notes on models it may update. Comments, which can email followers, need **Allow Messages That Notify Followers** in Settings.

To let the AI confirm a quotation without giving it general write access, use **Custom Tools**:

1. Create a server action on the model. Its code reads the arguments from `mcp_args`.
2. Create a custom tool that points to the action, and choose the groups who may run it.

## 4. Set each person's AI access

Open a user in **Settings > Users**, then the **AI Access** tab (MCP Administrators only). It can only lower what the person can do.

- **Allowed:** their Odoo rights and the Exposed Models rules decide.
- **Restricted by module:** choose a level for each module: No Access, Read, Read, Create, Update, or all of those plus Delete. Modules installed later follow **Other and Future Modules**, which starts at No Access.
- **Blocked:** no AI access at all, starting from the next call.
- **Blocked Odoo Models:** never reachable for this person, whatever the module level.
- **Blocked AI Apps:** this person cannot connect through these apps. Also turn off **Allow API Keys**, or a key can get around it.
- **Only These AI Apps:** if filled, this person can use only these apps. Use this when the limit has to hold, because anyone can register a blocked app again under a new name while registration is on.

A model belongs to the module that created it. `res.partner` belongs to Base, even though Contacts and Sales use it.

## 5. Check what happened

- **Audit Log:** every call, including denied and failed ones.
- **Connections:** OAuth connections, each with a Revoke button. Users see only their own.
- **Tool Tester:** run a tool as yourself, through the same checks. Writes are real.

## Common problems

| Problem | Likely cause |
|---|---|
| 401 from the client | Key expired or wrong, or OAuth not finished |
| 403 from the client | The user is not in the MCP User group |
| 503 | The server is switched off in Settings, or OAuth needs https |
| "Model is not exposed" | Add the model under Exposed Models |
| "Connection stopped working" after a password change | Changing a password ends that user's OAuth connections. Connect again |
| 429 | Rate limit reached. Raise Requests per Minute in Settings |
| Claude.ai cannot reach Odoo | Odoo is on a local network or plain http. Use Claude Code, or publish Odoo over https |
