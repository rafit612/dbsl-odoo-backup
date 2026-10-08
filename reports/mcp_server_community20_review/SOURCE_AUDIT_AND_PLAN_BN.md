# MCP Server 19 → Community 20: source audit, feasibility ও integration plan

**তারিখ:** ২ অক্টোবর ২০২৬, Asia/Dhaka।

## ১. কী সম্পন্ন হয়েছে

আপনার নির্দেশ অনুযায়ী প্রথমে আমাদের source GitHub-এ প্রকাশ করা হয়েছে:

- Repository: https://github.com/rafit612/dotbd-voip-platform
- Visibility: **PRIVATE**, GitHub API দিয়ে যাচাই করা হয়েছে।
- Branch: `main`।
- Local ও remote commit: `2c49a51ac25c2ee7f16a7371462e5f62146df148`।
- Content: `dotbd_voip`, এর মধ্যে Asterisk middleware/PBX source, এবং optional `dotbd_voip_enterprise` bridge।
- Git history নতুন clean snapshot; unrelated workspace files upload হয়নি।
- Live databases, recordings, `.local`, tenant cache, credentials/key files, virtual environment ও generated Graphify files বাদ দেওয়া হয়েছে।
- দুটো credential-bearing Asterisk configuration-এর publication copy placeholder `.example` করা হয়েছে। Original workspace configuration বদলানো হয়নি।

এরপর আপনার downloaded ZIP পাওয়া ও safely extract করা হয়েছে:

```text
ZIP: /home/odoo-dbsl/Downloads/mcp_server-19.0.2.2.0.zip
SHA-256: beed38ea36f3911ee3dc64ea3e64e058f651a68769e79b929a489b3d5e3cb0d0
Source: reports/mcp_server_community20_review/vendor_19/mcp_server/
```

Archive paths ও symlinks যাচাই করে extract করা হয়েছে; source execute/install করা হয়নি। Inventory: **৯৭টি file, ৬৮টি Python file, ১২টি XML file, ১৭টি built-in MCP tool এবং ৫৬২টি test method**। Source inventory ও key runtime/security paths review করা হয়েছে। এটি static audit; সব behaviour runtime-proven নয় এবং tests চালানো হয়নি।

Vendor MCP source private GitHub repository-তে যোগ করা হয়নি। License এবং ভবিষ্যৎ distribution arrangement পৃথক রাখতে হবে।

## ২. সিদ্ধান্ত

**আপনার Community 20 ও Dot BD VoIP-এর সঙ্গে এই module ব্যবহার করা feasible—কিন্তু unchanged 19.0 package install করা উপযুক্ত নয়। কয়েকটি নিশ্চিত compatibility blocker আছে।**

সফল port-এর পর আপনি পাবেন AI clients-এর জন্য standard business-tool interface: product/variant lookup, customer order/invoice/delivery status, controlled quotation/appointment actions এবং staff reporting। আমাদের business rules reusable করলে phone AI এবং staff assistant একই policy অনুসরণ করতে পারবে।

MCP যোগ করলেই নতুন speech engine, carrier channel capacity, provider quota বা automatic best-model selection তৈরি হবে না। সেগুলো existing AI routing/PBX service-এর দায়িত্ব।

## ৩. আগের report থেকে কী সংশোধিত হলো

| বিষয় | ZIP source দেখে পাওয়া তথ্য |
|---|---|
| Download | Exact ZIP এখন আছে; আগের CAPTCHA বাধা আর প্রযোজ্য নয় |
| Dependencies | `base`, `base_setup`, `mail`, `rpc`, `web`; শুধু `mail` নয় |
| Built-in tools | ১৭টি; listing-এর সংক্ষিপ্ত বিবরণ পূর্ণ tool inventory ছিল না |
| Rate limits | Default **off**; enabled হলে per-process/worker counter |
| API-key wizard | 19.0 assumption Odoo 20 scope handling-এর সঙ্গে মিলছে না |
| Security | Built-in permission gates ও custom-action gates source-এ আছে; correctness port/tests-এর পরে যাচাই করতে হবে |
| Group XML | Actual addon-এ category field নেই; অকারণে category→privilege conversion প্রয়োজন বলা ঠিক হবে না |
| Attachments | Scoped temporary download URL ও lazy binary resources আছে; removed field-access API port লাগবে |

## ৪. Exact package-এর architecture

Manifest version `19.0.2.2.0`, author much. Consulting, license OPL-1। Python requirements: `authlib>=1.6.12,<1.7.0`, `defusedxml`, `packaging`।

```mermaid
flowchart LR
    Client[MCP-capable AI client] --> HTTP[POST /mcp]
    HTTP --> Auth[API key or OAuth + MCP group]
    Auth --> Dispatch[Custom MCP dispatcher]
    Dispatch --> Builtin[Built-in tools: mcp.mixin]
    Dispatch --> Custom[Custom tools: Server Actions]
    Builtin --> Gate[Model + operation gate]
    Gate --> ORM[Odoo ORM / user access]
    Custom --> ActionGate[Action groups + caller access]
    ActionGate --> ORM
    Dispatch --> Audit[Audit logs / duration / errors]
```

`mcp.mixin` tool registry discovers decorated methods through Odoo model inheritance. তাই adapter addon দিয়ে নতুন compiled tools যোগ করার extension point আছে। Alternative custom tools Python Code Server Actions wrap করে।

Main native transport JSON-RPC request/response over HTTP; এটি low-latency voice WebSocket নয়। Handshake tools/resources capability ঘোষণা করে। বর্তমান source-এ prompts capability ঘোষণা করা হয়নি; automatic background subscriptions বা live business-event push ধরে নেওয়া যাবে না।

Legacy REST/XML-RPC surfaces-ও আছে; এগুলো native MCP-এর তুলনায় বাড়তি attack surface ও compatibility কাজ তৈরি করে। প্রথম rollout-এ native endpoint prioritise করা যুক্তিযুক্ত।

## ৫. Source-verified built-in tool list

| Tool | কাজ | আমাদের সম্ভাব্য ব্যবহার |
|---|---|---|
| `list_models` | Caller-এর accessible enabled models | Staff tool discovery |
| `get_record` | নির্দিষ্ট record | Order/request detail |
| `get_fields` | Model schema | Integration setup; customer-facing default নয় |
| `search_records` | Domain-based bounded search | Product বা order search |
| `aggregate_records` | Group/aggregate | Due/call outcome summaries |
| `read_attachment` | Authorized file/text/image/link | Approved document reference |
| `list_record_attachments` | Attached files list | Chatter files/recording reference |
| `list_resource_templates` | Lazy resource URI patterns | Client binary discovery |
| `get_current_context` | User/company/timezone context | Locale-aware assistant |
| `create_record` | Single record create | Controlled draft creation |
| `create_records` | Atomic batch create | Multiple lines/records |
| `update_record` | Single record write | Permitted edit |
| `update_records` | Atomic batch update | Permitted bulk updates |
| `delete_record` | Record unlink | Initial customer tools-এ বন্ধ রাখা উচিত |
| `call_model_method` | Enabled model-এর allowed public business methods | Staff business actions, carefully reviewed |
| `upload_attachment` | Linked attachment upload | Approved document workflow |
| `post_message` | Chatter note/comment | Action history |

**Model methods সম্পর্কে সীমা:** `allow_method_calls` একটি per-model opt-in; প্রতিটি business method-এর exact allowlist নয়। Private/generic/dangerous method blocks source-এ আছে, কিন্তু একটি custom method ভিতরে `sudo()` করলে caller ORM rights একাই যথেষ্ট defence নয়। আমাদের sensitive operations-এর জন্য curated tool preferable।

## ৬. Settings ও limits: actual defaults

| Setting | Default | Recommendation for our first rollout |
|---|---|---|
| Master MCP switch | Off | Configure permissions করে enable |
| OAuth login | On | Required clients অনুযায়ী enable |
| Request logging | On | Keep on; redact sensitive arguments |
| Per-user rate limiting | Off | Enable; global tenant limits আলাদা enforce |
| Request budget | 300/minute | Measured traffic দেখে tune; hard global quota নয় |
| Default result count | 25 | Voice tools-এ আরও compact output |
| Maximum result count | 100 | প্রয়োজন অনুযায়ী bound |
| Maximum batch size | 100 | Financial/customer action batches smaller |
| Smart fields | 15 | Explicit safe fields in adapter |
| Inline related items | 3 | Compact context |
| Attachment link TTL | 1 hour | Private recordings-এ shorter/custom access preferred |
| Audit retention | 30 days | Your operational policy অনুযায়ী |
| Browser Origin allowlist | Empty, permissive | Known browser clients অনুযায়ী configure |

MCP request body cap 10 MiB; attachment upload tool decoded content-এর সীমা body cap থেকে কম রাখে। PDF/Office extraction limited; document indexing addon থাকলে capability বাড়তে পারে। File-reading capability speech transcription নয়।

Audit log cleanup cron registry hook থেকে create হয়; OAuth garbage-collection cron XML-এ daily schedule আছে। তাই কেবল retention setting থাকার ভিত্তিতে automatic cleanup নেই বলা ঠিক নয়। Port-এর পরে actual cron execution verify করতে হবে।

## ৭. Odoo 20 compatibility: নিশ্চিত obstacles

এগুলো আপনার actual `odoo-20.0.post20260920` source-এর সঙ্গে static comparison থেকে পাওয়া। Runtime traceback তৈরি করে পরীক্ষা করা হয়নি।

| Priority | Issue | Exact evidence | Required port |
|---|---|---|---|
| P0 | Dispatcher import | Vendor `controllers/mcp_dispatcher.py:19` imports `CORS_MAX_AGE` from `odoo.http`; `:27` subclasses `http.Dispatcher`। 20 `http/__init__.py` ঐ names export করে না | Actual `odoo.http.dispatcher` interfaces ধরে imports/registration/pre-dispatch port |
| P0 | Old access CSV | Vendor `security/ir.model.access.csv:1` targets legacy `ir.model.access` structure। 20 `base/models/ir_access.py:66` defines `ir.access` | `ir.access.csv` এবং `operation`/`domain` access definitions; old external IDs mapping |
| P0 | Old record rules | Vendor `security/security.xml` creates `ir.rule` records; 20 source uses unified `ir.access` | Rule semantics faithfully convert; positive permission ও restrictions নিয়ে denial tests |
| P0 | Removed DB service import | Vendor `controllers/api.py:10–14` imports `odoo.service.db`; 20 service package-এ এই module নেই | Legacy database proxy remove/disable অথবা 20 implementation trace করে adapt |
| P1 | API-key scope mismatch | Vendor wizard passes context scope only if incoming scope false। 20 `res_users.py:1927` calls `_generate(description.scope, ...)`, default `rpc` | Native wizard scope selection extend with `mcp`; actual minted key scope verify |
| P1 | Removed field-access method | Vendor `models/mcp_mixin.py:460` calls `check_field_access_rights()`; 20 uses `check_field_access(field, operation)` | Binary access path port; permission-before-fetch denial tests |
| P1 | View/auth integration | Vendor API-key view adds separate `scope_mode` before duration | One coherent scope UI; inherited XML anchors ও identity checks verify |
| P1 | Multi-worker limits | Source counters per worker; default off | Shared Redis/proxy/DB limits for tenant hard budgets |
| P2 | Legacy RPC security | Extra REST/XML-RPC surfaces; source monkey-patches XML parser | Keep only needed surfaces; parser/global effects review |

**যেগুলো ইতিমধ্যে local 20-এ আছে:** `rpc` addon, `models.Constraint`, `check_access`, API-key `_generate` basic signature, binary token helper with `scope='binary'`, web `formatted_read_group`, Server Action groups। এগুলোকে অকারণে missing ধরে rewrite করার প্রয়োজন নেই।

Vendor package-এ custom frontend JavaScript নেই; বেশিরভাগ UI standard XML views/templates। তাই এই port-এ Owl 3 migration প্রধান obstacle নয়; HTTP/security/auth ports বেশি গুরুত্বপূর্ণ।

## ৮. Security ও tenant isolation: কী আছে, কী বাড়াতে হবে

### Source-এ থাকা controls

- MCP User membership required; inactive/invalid credential denied।
- Built-in tools model enablement ও per-operation switches যাচাই করে।
- Native OAuth read-only connection write-requiring tools hide/refuse করে।
- OAuth tokens hash-only; refresh rotation/reuse handling implementation আছে।
- Business execution caller environment-এ bind করা হয়; custom action definition sudo-read হলেও execution non-sudo caller environment-এ rebind করে।
- Failures savepoint-এর মধ্যে rollback; audit path independently guarded।
- Errors sanitized; attachment sizes/result counts/body sizes bounded।

এগুলো source-verified mechanisms; পূর্ণ penetration-test বা audited secure certification নয়।

### আমাদের জন্য gaps

1. MCP settings/model enablement database-wide; per-company VoIP policy panel নিজে থেকে আসে না। Separate customer databases হলে পৃথক deployment; shared database হলে tenant-aware adapter লাগবে।
2. `mcp.log`-এ explicit `company_id` নেই। Multi-company usage/billing trail-এর জন্য tenant/call/request identifiers add করতে হবে।
3. Generic model access safe field allowlist-এর বিকল্প নয়। AI keys/SIP passwords/provider settings models expose করা যাবে না।
4. Custom tool generic model operation flags bypass করে; তার action groups এবং underlying user/business checks-ই boundary।
5. Custom tool `is_readonly` trusted system-admin declaration; database read-only transaction guarantee নয়। ভুল label দিলে write action read-only OAuth session-এ available হতে পারে।
6. Temporary attachment link bearer URL; individual revoke নেই। API-key revoke করলেই আগে দেওয়া attachment link expire হবে—এমন promise করা যাবে না।
7. Phone number match পরিচয় খোঁজে সাহায্য করবে; caller identity authentication নয়। Invoice/private appointment access-এ appropriate verification লাগবে।
8. LLM tool retries, HTTP retries ও provider fallback-এ business action idempotent হতে হবে। Order/appointment/queued call duplicate prevention protocol নিজে দেয় না।

## ৯. আমাদের VoIP-এর সঙ্গে কীভাবে কাজ করবে

বর্তমান `dotbd_voip/models/dotbd_voip_ai.py:447` method `action_live_ai_tool()` active call guard করে। তাই staff MCP chat থেকে methodটি directly call করলে call-context check fail করতে পারে।

Proposed layers:

```mermaid
flowchart TB
    Phone[Customer phone] --> PBX[Asterisk middleware]
    PBX --> Voice[Gemini / supported voice orchestration]
    Voice --> VA[Voice adapter: verified tenant + call]
    Staff[Staff AI client] --> MCP[MCP server: OAuth / scoped key]
    MCP --> MA[dotbd_voip_mcp adapter]
    VA --> Service[Shared business services]
    MA --> Service
    Service --> Rules[Identity + company + consent + idempotency]
    Rules --> ORM[Odoo sales / account / stock / calendar / CRM]
    ORM --> Trail[Chatter + request ID + call audit]
```

প্রস্তাবিত new addon `dotbd_voip_mcp`; MCP server port-এর ওপর depend করবে। Existing business handlers reusable services-এ extract হবে। MCP vendor source copy করে proprietary business logic মিশিয়ে দেওয়ার প্রয়োজন নেই।

Phone voice path direct business adapter ব্যবহার করতে পারবে। MCP traversal বাধ্যতামূলক করে extra latency যোগ করার প্রয়োজন নেই। MCP-capable phone orchestration চাইলে session-এর শুরুতে approved tool schemas নিয়ে actual client adapter implementation লাগবে।

Middleware-এ এখনও local audio/cache থাকবে। Odoo authoritative business source থাকবে। MCP protocol নিজে audio cache sync, recordings retention বা PBX auto-configuration করে না।

## ১০. Business features ও benefits

নিচের features proposed adapter integration; vendor module install-এর সঙ্গে ready-made Dot BD features নয়।

| Feature | Customer benefit | Your operational benefit | Required control |
|---|---|---|---|
| Known customer lookup | নাম ধরে কথা, fewer repeated questions | Contact consistency | Identity verification appropriate to data |
| Product variants | Size/colour/material option clarification | Wrong orders কম | Exact variant ID; ambiguous matches ask |
| Quotation summary | Products, quantities, discount ও total পরিষ্কার | Fewer disputes | Odoo amounts, currency/tax correctness |
| Spoken yes/no | Clear approval-এর পর confirm/cancel | Traceable action | Source document/state + final consent |
| Invoice status | Paid/partial/unpaid ও due total | Faster collections | Residual amount; no duplicate customer reminder |
| Delivery status | Relevant shipment/product status | Fewer staff queries | Correct sale/picking association |
| Appointments | Free slots, change/cancel | Less manual scheduling | Timezone, attendee checks, slot contention |
| Support request | Request ID ও tracked progress | Department handover | Permissions/duplicate detection |
| CRM follow-up | Conversation-linked opportunity | Better sales trail | Policy deciding new vs reused opportunity |
| Call queue assistant | Pending/failed call explanation | Fast operations debugging | Existing retries/hours/parallel slots maintained |
| Recording/transcript access | Staff context | Single traceable call artifact | Restricted access; retention rules |
| Management reports | Indirect service quality | Natural-language KPI queries | Structured aggregates; reconciled counts |

### Example: variant product order

1. Customer বলে “নীল শার্ট medium চাই”।
2. Lookup tool exact catalogue/attributes দেখে candidates দেয়।
3. Product ambiguous হলে AI product name clarifies; unavailable variant হলে alternatives বলে।
4. Exact `product.product` variant, quantity, price, discount ও stock যাচাই হয়।
5. Customerকে total ও selected variants read-back করা হয়।
6. Confirmed intent নিয়ে draft/order policy অনুযায়ী action; chatter-এ call/request identity থাকে।

### Example: unpaid invoice reminder

1. Existing reminder scheduler customer-wise due invoices aggregates।
2. Paid invoices exclude; partial invoices-এর residual include; currency আলাদা।
3. Office calling hours/parallel capacity/quota policy apply।
4. Greeting cached audio; body current Odoo facts থেকে generated।
5. Result once-only log; MCP staff tool একই record-এর status জানতে পারবে।

এই workflow-এর scheduling/voice parts বর্তমান VoIP system-এ থাকে; MCP reporting বা controlled business actions standardise করে।

## ১১. Recommended curated tool contracts

| Proposed tool | Inputs | Output / effects |
|---|---|---|
| `lookup_sale_products` | query, relevant attribute selections | Safe candidates; variant IDs; price/stock facts |
| `get_verified_customer_status` | server-bound identity, optional reference | Latest allowed order/invoice/delivery summary |
| `get_customer_due_summary` | verified partner context | Currency-wise outstanding totals |
| `prepare_customer_quotation` | exact variants, quantity, idempotency key | Draft reference; deterministic amounts |
| `apply_quotation_decision` | document ID, yes/no, consent, idempotency key | Confirm/cancel once; audit result |
| `get_appointment_slots` | service/staff/day/timezone | Available slots only |
| `apply_appointment_decision` | appointment ID, consent/action | Policy-approved confirm/change/cancel |
| `submit_support_request` | department, summary, call context | Request ID; responsible staff |
| `get_outbound_queue_status` | staff-approved filters | Scheduled/current/failed reasons |
| `retry_outbound_job` | job ID, authorized intent | Existing queue rules; no duplicate dispatch |

Caller-supplied `company_id`, phone number বা partner ID থেকে privileges পাওয়া যাবে না। Context server-authoritative হবে। Customer route এবং staff route-এর permissions আলাদা থাকবে।

## ১২. Four providers/model fallback-এর সঙ্গে সম্পর্ক

MCP tools usable হতে AI client-এর tool-calling/adapter capability লাগবে। Provider-এর text/TTS/live audio features এক জিনিস নয়।

প্রস্তাবিত routing policy:

1. Job capability নির্ধারণ: text, STT, TTS, live dialogue বা business action।
2. Compatible enabled models-এর priority, language suitability, health/cooldown এবং known quota state দেখা।
3. Eligible model fail হলে compatible next model/provider; failure classification ও retry-after store।
4. Business tool executed হয়ে গেলে provider fallback একই action আবার execute করবে না। Persisted tool result/idempotency state reuse।
5. All eligible models unavailable হলে queue/support fallback; quota unknown হলে “free token নিশ্চিত” বলা যাবে না।

Gemini Live-এর duplex conversation, ElevenLabs TTS, Groq configured speech/text এবং Vapi orchestration role আলাদা। অন্য provider দিয়ে STT→LLM→TTS conversation বানানো feasible, কিন্তু orchestration code দরকার; MCP install সেই missing audio pipeline তৈরি করে না।

## ১৩. Performance ও cost

- Catalogue descriptions/variant lists per-company cache করা যায়; price/stock/financial actions final live recheck।
- Frequently repeated greeting/closing audio current middleware cache-এ থাকবে; MCP এখানে audio file regeneration trigger নয়।
- Only required fields/results পাঠালে token ও bandwidth কমার সম্ভাবনা আছে; measured result ছাড়া savings percentage বলা যাবে না।
- Full attachments/base64 বা enormous field schemas default voice response নয়।
- MCP tools/list once per session/cache revision; every speech turn-এ model discovery নয়।
- Per-tenant request budget, SQL/query timeout, pagination ও global concurrency limit লাগবে।
- Additional HTTP tool hop latency বাড়াতে পারে। Same-host service reuse/direct voice adapter রেখে latency benchmark করতে হবে।

## ১৪. Community বনাম Enterprise ও licensing obstacle

আপনার Enterprise source-এ official `ai_mcp` আছে; license OEEL-1, dependency `ai`। এটি downloaded third-party addon থেকে আলাদা। Community instance-এ এই third-party port-এর জন্য official Enterprise module প্রয়োজন—এমন dependency manifest-এ নেই।

দুটো MCP implementations একই `/mcp` route publish করে; এক instance-এ দুটো একসঙ্গে enable করার পরিকল্পনা করা উচিত নয়।

ZIP-এর LICENSE OPL-1: free listing থেকে download হলেও এটি permissive open-source package নয়। LICENSE-এ modified copies publish/distribute করার নিষেধ রয়েছে। Vendor module বা port private/public repository/client package-এ distribute করার আগে applicable permission/terms পরিষ্কার করতে হবে। এখানে source user-requested local audit-এর জন্য রাখা হয়েছে; vendor code GitHub-এ upload করা হয়নি।

Independent `dotbd_voip_mcp` addon এবং vendor module separate রাখা ভবিষ্যৎ maintenance ও distribution planning সহজ করবে। Vendor-এর 20-ready version পাওয়া গেলে maintaining our own fork-এর কাজ কমতে পারে।

## ১৫. Phased implementation plan

### Phase A — 20 compatibility port

- Vendor source pristine রাখুন; আলাদা local development copy।
- HTTP imports/dispatcher adapt; removed DB service path handle।
- Legacy ACL/rules unified access format-এ faithful conversion।
- Native API-key scope integration; removed field-access call replace।
- XML/API response/OAuth flow actual 20-এর সঙ্গে মিলানো।
- Isolated Community 20 database install/upgrade verification।

**Exit:** no install/import blocker; authenticated initialize/tools/list/read and denial checks work।

### Phase B — Read-only business adapter

- Products/variants, latest order/payment/delivery, support request ও outbound queue tools।
- Explicit safe fields, customer identity ও company binding।
- Staff connection read-only rollout; no finance write access।

**Exit:** correct facts, correct tenant, inaccessible records denied, bounded results।

### Phase C — Controlled actions

- Shared business services extracted from call-bound handlers।
- Quotation/appointment/support actions; policy enable switches।
- Approval + state recheck + idempotency + chatter evidence।
- Voice adapter current Gemini/function-call path-এর সঙ্গে same service ব্যবহার।

**Exit:** repeated requests cannot duplicate documents/calls; unclear answers do not alter state।

### Phase D — Operations

- Tenant-attributed logs/KPIs; provider/tool errors; latency metrics।
- Shared hard rate limit; Origin/proxy/IP trust configuration।
- Retention/attachment access policies; audit masking।
- Client integration configuration ও optional external automation।

### Phase E — Production

- Tested port + adapter release; dependency versions pinned।
- Deploy window/rollback plan, user groups/scoped keys ও endpoints configured।
- Module upgrade + service restart + MCP client reconnect।
- Auth/read/action/tenant/voice/queue smoke checks; outcomes report।

## ১৬. Required validation plan — এখনো চালানো হয়নি

1. Vendor existing ৫৬২ test methods থেকে 20-compatible suite identify/port; number alone passed result নয়।
2. Invalid/expired/revoked key, inactive user, wrong group, OAuth read-only write denial।
3. Refresh rotation/reuse detection, audience binding, browser consent cancellation।
4. Wrong company/customer record: lookup ও action দুটো denial।
5. Product variant/name ambiguity, discount/negative discount line, taxes/currency।
6. Quote yes/no/unclear outcome, latest stage change, repeated action।
7. Concurrent appointment slot claims; timezone; cancellation policy।
8. Batch operation mid-failure rollback; no partial write reported as success।
9. Attachment expired link, field-level permissions, oversized upload, retained recording deletion।
10. Multi-worker requests/global limits, disabled tool visibility, config cache invalidation।
11. Existing browser softphone two-way audio, outbound force/retry/hours/slots regressions।
12. Real MCP client handshake/list/call/resources and reconnect after upgrade।

Current scope ছিল GitHub publication + source audit/report/plan; MCP install, migration, provider tests বা production deployment করা হয়নি।

## ১৭. Feasibility summary

| Area | Assessment |
|---|---|
| Community business-data MCP | Feasible after port |
| Unchanged 19 package on local20 | Confirmed source blockers; unsuitable |
| Product/variant/status read tools | Good initial scope |
| Financial/appointment writes | Feasible with curated services, confirmation and tests |
| Reuse existing phone AI handlers | Partial; call guards require adapter/service refactor |
| Automatic full provider fallback from MCP | Not supplied by addon |
| True multi-tenant operational dashboard | Extra fields/policies/metrics needed |
| Future updates | Separate adapter helps; vendor core changes still require merge/regression |
| Production readiness today | Not installed/tested; not ready to certify |

**Recommended next implementation:** Phase A port, তারপর Phase B read-only integration। Source inspection ছাড়া generic everything-access চালু করার বদলে exact business contracts implement করুন।

## ১৮. Evidence index

Vendor references relative to `vendor_19/mcp_server/`:

- `__manifest__.py` — exact version/dependencies/license।
- `models/mcp_tools_read.py:364` onward — ৯ read tools।
- `models/mcp_tools_write.py:341` onward — ৮ write/action tools।
- `controllers/mcp_dispatcher.py:19`, `:27` — HTTP imports/base class mismatch।
- `controllers/api.py:10` — removed database service import।
- `security/ir.model.access.csv:1`, `security/security.xml:21` — old access/rule structures।
- `models/res_users_apikeys.py:36`, `:45` — scope override।
- `models/mcp_mixin.py:460` — removed binary field-access API।
- `models/res_config_settings.py:39` — rate-limit defaults; `:54` retention; `:112` origins।
- `models/mcp_custom_tool.py:152`, `:205`, `:238` — readonly labeling, group guard, caller execution।
- `controllers/mcp.py:554`, `:615` — read-only gate, savepoint execution।
- `models/mcp_log.py:342` — log cleanup cron hook।
- `models/oauth_token.py` — hashed token lifecycle।

Local20 core root `odoo_20.0.20260920/odoo-20.0.post20260920/`:

- `odoo/http/__init__.py`, `odoo/http/dispatcher.py:47` — new import layout।
- `odoo/addons/base/models/ir_access.py:66` — new access model।
- `odoo/service/__init__.py` — available service modules।
- `odoo/addons/base/models/res_users.py:1920` — native scope-aware key wizard।
- `odoo/orm/models.py:2737` — field-access check interface।
- `addons/web/models/models.py:1022` — grouping API still available।
- `addons/rpc/__manifest__.py` — dependency available in Community tree।

Audit artefacts:

- `evidence/source_inventory.json`: file hashes, symbols, tools, test-method inventory।
- `evidence/review_status.json`: exact ZIP ও work status।
- `evidence/github_upload.json`: publication receipt।

আগের `REPORT_BN.md` ছিল ZIP না পাওয়ার preliminary report; এই source audit তার download/compatibility findings supersede করে।
