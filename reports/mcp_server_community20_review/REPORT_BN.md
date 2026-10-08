> **Update — ২ অক্টোবর ২০২৬:** Exact ZIP পাওয়া গেছে; updated source findings ও plan পড়ুন [SOURCE_AUDIT_AND_PLAN_BN.md](SOURCE_AUDIT_AND_PLAN_BN.md)। নিচের preliminary download status পুরোনো।

# MCP Server → Odoo Community 20 → Dot BD VoIP: মূল্যায়ন ও integration report

পর্যালোচনার তারিখ: ২ অক্টোবর ২০২৬।

## ১. সিদ্ধান্ত ও কাজের বর্তমান অবস্থা

**এই module সফলভাবে Odoo 20-এ port করা গেলে Community Odoo-র business data ও নির্দিষ্ট actions MCP clients-এর কাছে দেওয়া সম্ভব হবে। আমাদের VoIP-এর জন্য এর মূল লাভ: একই business rules দিয়ে phone AI, staff assistant ও external automation চালানো।**

তবে এটি এখনো port করা, install করা বা production-এ deploy করা হয়নি। exact vendor ZIP download-ও সম্পন্ন হয়নি: Apps Store-এর download form CAPTCHA verification চায়। Vendor repository anonymous access-এ পাওয়া যায়নি। ZIP attach করতে বলা হয়েছে। অন্য MCP package-কে এই module বলে download করা হয়নি।

এই report-এর তিন ধরনের তথ্য:

- **Vendor claim:** Apps Store description; module source না পাওয়ায় independently audited নয়।
- **Local source verified:** আপনার Community/Enterprise 20 source এবং `dotbd_voip` code-এ দেখা implementation। Production database/runtime পরীক্ষা নয়।
- **Proposed:** আমাদের module-এ ভবিষ্যতে যোগ করার architecture, features ও acceptance criteria।

## ২. Exact module সম্পর্কে vendor-এর সংক্ষিপ্ত বিবরণ

`mcp_server`, much. Consulting, listed release `19.0.2.2.0`; dependency `mail`; license OPL-1। Listing-এ 16–19 versions আছে, 20 নেই। Native `/mcp`, Streamable HTTP/JSON-RPC, OAuth 2.1/PKCE, API keys, model whitelist, operation permissions, audit logs ও rate limits উল্লেখ আছে। Built-in tools দিয়ে search/read/create/update/delete/aggregate, field inspection, chatter ও attachments access; custom Server Actions-ও expose করা যায়। Python requirements হিসেবে Authlib, defusedxml ও packaging উল্লেখ আছে। Custom actions-এর access boundary generic model flags থেকে আলাদা—তাই শুধু model checkbox-কে protection ধরে নেওয়া যাবে না।

এসব advertised capability; ZIP audit ও local tests-এর আগে verified security বা compatibility বলা যাবে না। Free download মানেই open-source license নয়। Redistribution/marketplace packaging-এর আগে OPL-1 terms পরীক্ষা করতে হবে। [Exact vendor listing](https://apps.odoo.com/apps/modules/19.0/mcp_server)

## ৩. Community বনাম Enterprise: আপনার ক্ষেত্রে কী প্রযোজ্য

আপনার Enterprise 20 source-এ official `ai_mcp` addon পাওয়া গেছে। Manifest-এ `depends: ['ai']`, license `OEEL-1`; controller-এ `/mcp` endpoint ও MCP-scoped bearer authentication আছে। এটি third-party `mcp_server` থেকে আলাদা implementation।

Community source-এ ঐ Enterprise addon পাওয়া যায়নি। Third-party module-এর listed dependency `mail` হওয়ায় Community integration-এর পথ আছে; কিন্তু installation compatibility ZIP ছাড়া নিশ্চিত নয়। Official Enterprise addon কপি করে Community-তে বসানোর পরিকল্পনা এখানে করা হচ্ছে না।

| বিষয় | Community 20-এ proposed third-party port | আপনার Enterprise 20 source-এর official addon |
|---|---|---|
| Implementation | `mcp_server` vendor code | `ai_mcp` Odoo code |
| 20 compatibility | Port ও verification প্রয়োজন | আপনার 20 source-এ উপস্থিত |
| License | OPL-1 listing | OEEL-1 manifest |
| Integration | নিজস্ব business adapter লাগবে | নিজস্ব business adapter লাগবে |
| একই instance-এ দুটো | `/mcp` route collision এড়াতে একটি বেছে নেওয়া উচিত | একই সতর্কতা |

শুধু version number `19.0` থেকে `20.0` করলেই compatibility প্রমাণ হয় না।

## ৪. MCP যোগ করলে আপনি কী পাবেন

MCP হলো AI client-এর কাছে structured tools প্রকাশের protocol। Client tool list পড়ে, প্রয়োজনীয় arguments দিয়ে tool call করে, result পায়। MCP নিজে speech model, call carrier বা order policy নির্ধারণ করে না। [Official MCP tool specification](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)

আপনার জন্য proposed ব্যবহার:

1. Staff assistant-কে বলা: “আজকের failed AI calls দেখাও এবং কারণ অনুযায়ী ভাগ করো।”
2. Sales assistant-কে বলা: “এই customer-এর latest quotation, discount ও payment balance দেখাও।”
3. Support assistant: “Request ID দিয়ে transcript summary ও assigned staff বের করো।”
4. Customer phone AI: verified customer-এর order/invoice/delivery status structured tool দিয়ে জানা।
5. Approved workflow: quotation draft তৈরি, selected variant যোগ, appointment slots দেখা বা appointment request করা।
6. Manager reporting: pending outbound queue, provider failures, confirmation outcomes ও department workload।
7. External automation: MCP-capable software-কে একই scoped business tools ব্যবহার করতে দেওয়া। নির্দিষ্ট client-এর authentication/transport support আলাদাভাবে যাচাই করতে হবে।

এটি generic model access-এর সম্ভাবনা; উপরের customer-facing workflows exact module install করলেই তৈরি হয়ে যাবে না। আমাদের adapter ও rules লাগবে।

## ৫. আমাদের VoIP code-এর সঙ্গে বাস্তব মিল

Local `dotbd_voip` manifest-এ `mail`, `phone_validation`, `sms`, `crm`, `sale` dependency আছে। `models/dotbd_voip_ai.py`-তে product lookup, caller records, draft quotation management, appointment availability/booking/management ও confirmed customer-order tools রয়েছে।

**গুরুত্বপূর্ণ সীমা:** `action_live_ai_tool()` বর্তমানে `ongoing` call ও নির্দিষ্ট source যাচাই করে। Staff MCP chat-এ ongoing phone call না থাকলে এই method সরাসরি ব্যবহার উপযোগী নয়। কিছু branch-এ privileged lookup-ও আছে; MCP exposure-এর আগে সেগুলোর caller/company boundary review প্রয়োজন।

Proposed refactor:

```mermaid
flowchart LR
    Voice[Phone AI: Gemini / configured voice route] --> VAdapter[Voice tool adapter]
    Staff[Staff MCP client] --> MCP[MCP authentication + scoped tools]
    MCP --> MAdapter[Dot BD MCP adapter]
    VAdapter --> Rules[Shared business services]
    MAdapter --> Rules
    Rules --> Odoo[Odoo ORM + permissions + company rules]
    Odoo --> Sales[Sales / CRM / Inventory / Accounting / Calendar]
    Voice --> PBX[Asterisk middleware: SIP + RTP + audio]
```

Business services-এ lookup/action rules থাকবে; voice adapter call context দেবে; MCP adapter authenticated user context দেবে। এতে future changes দুই জায়গায় আলাদাভাবে লিখতে হবে কম।

প্রস্তাবিত addon: `dotbd_voip_mcp`, dependencies `dotbd_voip` ও ported `mcp_server`। এটি design proposal; এখনো directory বা implementation তৈরি হয়নি।

## ৬. Feature matrix: client ও আপনার business-এর benefits

নিচের সব MCP-facing কাজ proposed adapters-এর মাধ্যমে হবে। সংশ্লিষ্ট Odoo app/model installed থাকতে হবে।

| ক্ষেত্র | Proposed AI কাজ | Customer benefit | Business benefit / সীমা |
|---|---|---|---|
| Contacts | Verified customer lookup; preferred name/language | একই পরিচয় বারবার বলতে হবে কম | Phone match একা sensitive access-এর authentication নয় |
| Products | Variant, attribute, sale description ও price lookup | ভুল size/colour order কম | Order line-এ exact `product.product` variant লাগবে |
| Inventory | Available quantity ও warehouse-aware availability | বাস্তব stock তথ্য | Snapshot stale হতে পারে; final order-এ recheck |
| Quotation | Draft prepare; total/discount summary; explicit decision | কী কিনছেন ও কত discount বুঝবেন | Financial figures deterministic Odoo calculation থেকে |
| Sales status | Latest matching order ও stage | দ্রুত order status | একাধিক order হলে customer-কে disambiguate করতে হবে |
| Invoice | Paid/partial/unpaid ও residual total | পরিষ্কার বকেয়া তথ্য | Refund, currency ও commercial partner aggregation rules |
| Delivery | Picking status, relevant products, expected date | একই call-এ shipment তথ্য | Expected date-কে guaranteed delivery বলা যাবে না |
| Calendar | Available slots, booking, change/cancel request | সহজ appointment | Timezone, attendee availability ও concurrent booking check |
| CRM | Lead/opportunity with call linkage | Follow-up হারাবে কম | Duplicate rules ও existing opportunity re-use policy |
| Support | Request ID, department routing, escalation | Tracking reference | Helpdesk Enterprise হলে optional integration; request model Community path |
| Recordings | Authorized recording reference ও transcript summary | Staff continuity | Scoped access; attachment enumeration unrestricted নয় |
| Outbound | Queue inspection, permitted retry/force/done | Repeated calls কম | Existing schedule/capacity/idempotency rules বজায় রাখতে হবে |
| Reporting | Call outcomes ও usage summaries | Indirect service improvement | AI answer reconciled with actual record counts |

## ৭. প্রথমে কোন MCP tools expose করা উচিত

### Read tools

- `lookup_products`: নাম, variants, sale price ও safe description।
- `get_customer_order_status`: verified customer binding; order/invoice/delivery summary।
- `get_customer_due_summary`: outstanding amounts, currency ও relevant invoice references।
- `get_appointment_slots`: permitted staff/service ও timezone-aware free slots।
- `get_call_request_status`: request ID ও scoped status।
- `get_outbound_queue_summary`: staff/manager permissions অনুসারে pending/failed state।

### Controlled action tools

- `prepare_quotation`: selected variants ও quantities দিয়ে draft; policy limit প্রয়োগ।
- `apply_quotation_decision`: explicit approval, quotation identity ও current stage যাচাই।
- `request_appointment`: validated slot, customer ও staff context।
- `submit_support_request`: department, summary ও deduplication key।
- `retry_outbound_call`: authorized staff action; safe retry semantics।

এই names proposed; vendor-এর built-in tool names বলে ধরে নেওয়া যাবে না। Generic `write` দিয়ে sale state বদলানোর বদলে Odoo business methods ও আমাদের policy service ব্যবহার করতে হবে। Invoice paid করার জন্য invoice state লিখে দেওয়া যাবে না; accounting workflow লাগবে।

## ৮. Customer identity, company isolation ও controlled actions

প্রস্তাবিত বাধ্যতামূলক rules:

1. Staff MCP user ও phone customer-এর identity আলাদা। Customer tool-এ server-bound tenant/call/customer context থাকবে। Client পাঠানো `company_id` বা `partner_id` বিশ্বাস করে access দেওয়া যাবে না।
2. Caller ID known contact খুঁজতে সাহায্য করবে; invoice বা private records প্রকাশের আগে risk-appropriate identity verification লাগবে।
3. Read tools-এ minimum fields; AI provider keys, SIP passwords, token records বা system config expose নয়।
4. Writes-এ explicit confirmed intent, source record ID, allowed state ও policy limits যাচাই।
5. Repeated tool calls/transport retries-এ একই quotation/appointment বা outbound job দ্বিতীয়বার তৈরি নয়। Unique idempotency key ও transaction boundary লাগবে।
6. Quote confirmation-এর সময়ে latest price/discount/stock recheck। Clear answer না পেলে status unchanged ও staff review।
7. Audit-এ actor, tenant, call/request ID, tool, document, decision ও result থাকবে; API secrets থাকবে না।
8. Recording/transcript-কে untrusted content ধরতে হবে; এর ভেতরের কথাকে admin instructions হিসেবে চালানো যাবে না।

Security skill-এর referenced ASVS data files এই installation-এ পাওয়া যায়নি। তাই এখানে ASVS requirement-number compliance দাবি করা হয়নি। Plan controls বাস্তব implementation ও permission tests দিয়ে যাচাই করতে হবে।

## ৯. Odoo 19 → 20 port-এর বাস্তব checklist

ZIP পাওয়ার পরে vendor code দেখে নিচের compatibility areas audit করতে হবে:

| Area | Local 20 evidence | Port কাজ |
|---|---|---|
| Access definitions | Core addons-এ `ir.access.csv`, operation/domain format | Vendor legacy ACL থাকলে নতুন model/security format-এ convert |
| Groups | `res.groups`-এ `privilege_id` আছে | Category/group XML mappings যাচাই |
| HTTP | Core routing/dispatcher নতুন package layout; `jsonrpc` dispatcher | Vendor imports, decorators, response/error handling trace |
| Bearer keys | `auth='bearer'` route-এ `bearer_scope` required assertion | Module scope ও authentication API actual 20-এর সঙ্গে মিলানো |
| ORM | Business models আপনার 20 snapshot-এর সঙ্গে মিলাতে হবে | Field names, constraints, method signatures, domains inspect |
| OAuth | Token issuance/revocation/refresh behaviour independently test | PKCE, consent, resource binding, expiry ও denial tests |
| Views/settings | Actual vendor XML/assets অজানা | XPath, groups, settings layout ও asset registration যাচাই |
| Client protocol | Native client compatibility প্রমাণিত নয় | initialize/list/call/errors/resources sequence test |
| Migration | Existing 19 data থাকলে mapping লাগবে | ACL/model configs/audit records/token migration plan |

উপরের table vendor-এর confirmed bugs নয়; আমাদের source-এর changes দেখে প্রয়োজনীয় audit areas। ZIP ছাড়া code-level patch list বা effort estimate নির্ভরযোগ্য নয়।

## ১০. Performance, cache ও bandwidth design

- Product catalogue/ordinary descriptions short-lived cache করা যায়; cache tenant, language ও permissions অনুযায়ী আলাদা করতে হবে।
- Invoice balance, order confirmation ও stock commitments live Odoo check থেকে নিতে হবে।
- Voice path-এ unnecessary MCP discovery প্রতি speech turn-এ নয়; approved tool schemas session-level cache করা যায়।
- MCP results ছোট structured summaries: entire sale/invoice objects বা recording base64 default response নয়।
- Pagination, field whitelist, query timeout ও per-tenant budgets থাকবে।
- MCP request arrival নিজে outbound scheduler নয়। Call generation, carrier slots, quota cooldown ও office hours existing queue service-এ থাকবে।
- MCP যোগ করলে latency automatically কমবে না। অতিরিক্ত network/tool hop বাড়তে পারে; direct voice business adapter রাখা ও measured latency comparison প্রয়োজন।

## ১১. Provider/model fallback-এর সঙ্গে সম্পর্ক

আপনার Gemini, Groq, ElevenLabs ও Vapi configuration MCP install করলেই নতুন fallback engine পাবে না। MCP business tools-এর transport; provider routing আলাদা component।

Proposed unified routing-এ প্রতিটি job-এর required capability স্পষ্ট থাকবে: text reasoning, transcription, TTS বা live dialogue। Compatible enabled model-গুলোর health, configured priority, language suitability, observed failures ও cooldown দেখে route নির্বাচন হবে।

TTS-only engine-কে bidirectional live conversation replacement হিসেবে ব্যবহার করা যাবে না; STT + reasoning + TTS orchestration implement করলে আলাদা conversational route হতে পারে। quota unknown মানে free quota confirmed নয়। MCP নিজে token quota বাড়ায় না বা free models guarantee করে না।

## ১২. স্থানীয় verification ও production acceptance plan

এই turn-এ module installation বা runtime tests করা হয়নি; নিচেরটি proposed test plan।

1. Exact ZIP obtain → SHA-256, manifest, LICENSE ও archive contents inspect।
2. Vendor code audit → dependencies, ACLs, OAuth, routes, tools, audit safety।
3. Isolated Community 20 database-এ port ও install।
4. Read-only staff connection: products/quotations/status tools test।
5. Denial tests: wrong company, unauthorized customer, revoked/expired token, disabled write permission।
6. Draft quotation: exact variant, discount calculation ও clear approval; repeated identical request duplicate তৈরি করবে না।
7. Calendar: overlapping slot booking ও timezone tests।
8. Outbound: schedule, force, retry, done ও duplicate-call prevention regression।
9. Gemini/other supported voice routes: audio path unchanged কি না, tool latency ও fallback behaviour verify।
10. Restart + module upgrade + client reconnect; tool discovery ও current code version verify।
11. Production deploy কেবল verified port/integration-এর পর; installation success, client smoke test, tenant isolation ও audit result report।

## ১৩. Recommended rollout order

**Phase 1:** Community 20 port + read-only product/status/queue/report tools।

**Phase 2:** Shared business services + controlled draft quotation/support/appointment actions।

**Phase 3:** Explicit voice confirmation, customer verification, idempotent actions ও phone AI adapter integration।

**Phase 4:** Client automation, BI summaries ও optional non-Odoo connectors; tenant permissions ও operational metrics।

প্রথম practical win হবে staff assistant থেকে pending calls, provider errors, customer order stages ও product variants দেখা। সবচেয়ে বড় long-term benefit হবে একই audited business services phone AI এবং staff tools-এ পুনর্ব্যবহার।

## ১৪. Evidence pointers

Paths workspace root `/home/odoo-dbsl/Downloads/odoo`-এর relative:

- `odoo_20.0.20260920/custom_addons/dotbd_voip/__manifest__.py:39` — dependencies।
- `odoo_20.0.20260920/custom_addons/dotbd_voip/models/dotbd_voip_ai.py:447` — active-call guard ও tool dispatch।
- একই file `:480`, `:595`, `:679`, `:757`, `:830`, `:909` — feature gates, quotations, appointments, catalogue ও order paths।
- `odoo_20.0.20260920/custom_addons/dotbd_voip/models/dotbd_voip_outbound.py:1536` — scheduler entry।
- একই file `:1652` — dispatch slots।
- `odoo_20.0.20260920/odoo-20.0.post20260920/addons/sale/security/ir.access.csv:1` — 20 access format।
- `odoo_20.0.20260920/odoo-20.0.post20260920/odoo/addons/base/models/res_groups.py:44` — group privilege field।
- `odoo_20.0.20260920/odoo-20.0.post20260920/odoo/http/routing_map.py:206` — bearer scope assertion।
- `odoo_20.0+e.20260920/odoo-20.0+e.20260920/odoo/addons/ai_mcp/__manifest__.py` — official Enterprise implementation।
- একই addon `controllers/mcp_controller.py:19` — native `/mcp` route।
- `evidence/apps_listing_19.html` — fetched vendor page snapshot; **এটি module ZIP নয়**।
- `evidence/review_status.json` — download/audit/install status ও listing checksum।

Companion [mcp-server-odoo repository](https://github.com/ivnvxd/mcp-server-odoo) আলাদা Python package; এটিকে exact Odoo addon-এর replacement বলা হয়নি।
