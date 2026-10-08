# dotbd_voip: feature parity with Odoo Enterprise Phone

Sources checked on 2026-09-25: Enterprise `voip` source for 18.0, 19.0 and 20.0
(`odoo_*+e.*/odoo/addons/voip*`), OCA `voip_oca` 19.0
(`~/Downloads/connector-telephony-19.0.zip`), and the Odoo 18/19/20 release notes.

## Done

| Feature | Enterprise | Test |
|---|---|---|
| Browser softphone (SIP.js over WSS), incoming/outgoing, mute, hold, DTMF keypad | 18-20 | demo_call_tour |
| Recent / Contacts / Next Activities tabs with search | 18-20 | demo_data_tour |
| Contact card: call, email, open/create contact, schedule activity; activity done/edit/cancel/open document | 18-20 | demo_data_tour |
| Transfer: direct, ask first, back to you when not answered, to a contact, to my phone | 19 release notes | softphone_features_tour |
| Do Not Disturb with a timer | 19 | softphone_features_tour, test_dnd_timer |
| Smart keypad (T9 name search + number digits) | 19 | softphone_features_tour, test_t9_search |
| Keyboard digits sent as tones during a call | 20 | (manual) |
| Add to / remove from call queue (list action + form button) | 18-20 | test_add_to_call_queue |
| Call recording: disabled / user choice / always | 19 | (needs a PBX) |
| Ring another phone first ("call from another device") | 18-20 | test_external_phone_method |
| One registration per browser (main tab), other tabs can still call | 19-20 | (manual) |
| Call log, notes after the call, missed-call counter, pivot/graph | 18-20 | test_softphone_api |
| Demo mode + demo data | 18-20 | demo_call_tour, demo_data_tour |
| Enterprise bridge (auto-install) | - | dotbd_voip_enterprise tests |
| Grandstream GXP desk phone: click-to-dial, Action URL events, incoming popup | ours only | desk_phone_tour, test_desk_phone |

## Added on 2026-09-26 (all-rounder pass for call centers, IT helpdesks and CRM)

| Feature | Enterprise | Test |
|---|---|---|
| Every finished call posted in the record's chatter (switch in Phone settings) | 18-20 | test_call_center |
| Clickable number on call activities in any chatter | 18-20 | call_center_tour |
| Call form: Linked Records tab (contacts, leads, tickets, orders, tasks, applicants, employees) | 19 | test_call_center, dotbd_voip_crm |
| Contact card: Call history, Go to, Create (opportunity, ticket, quotation, task, applicant) | 19-20 | crm_card_tour |
| "Log this call on…" any linked record | 20 | call_center_tour |
| Call outcomes (Resolved, Call back, Escalated…) + reporting | ours | call_center_tour |
| Record / stop button (policy "users decide") + audio player (K/J/L, speed, download) | 19-20 | call_center_tour |
| Officer role (sees all calls) | 19-20 | test_call_center |
| Country flag + code picker, from Odoo's country list | 19-20 | phone_window_tour |
| Microphone permission, microphone / speaker / ringtone device | 20 | phone_window_tour |
| Mobile: always ask / Odoo Phone / phone's dialer | 18-20 | phone_window_tour |
| Plain-language PBX and microphone errors | 18-20 | (manual) |
| Conference: add a person, merge, remove (mixed in the browser) | 20 | conference_tour |
| Move the call to my desk phone or mobile | 20 | (manual) |
| Join / leave the support queue (PBX codes, Asterisk *45/*46 included) | 20 | conference_tour |
| "On a call" presence in Discuss | 20 | test_call_center |
| Optional links: CRM, Helpdesk (if a module provides `helpdesk.ticket`), Sales, Project, Recruitment, HR | 19-20 | test_apps, test_crm |
| Send SMS from the contact card when Odoo SMS is installed | 19-20 | test_sms |

## AI language support

Phone > Configuration > AI and IVR Languages contains Gemini Live's published
99-language catalog (Norwegian's `no` and `nb` codes share one entry). English and Bengali are enabled initially; other entries
are opt-in. Admins can add company-specific languages, provider locale codes,
language guidance, and a preferred Gemini Live model. Language choices in IVR
remain one DTMF digit each (0-9). Sylheti, Chittagonian, and other seeded
Bangladesh varieties are marked Pilot because providers list Bengali but do not
separately certify those dialects. Chittagong Hill Tracts languages are
Human Only until the configured speech model is evaluated with native speakers.

The Community VoIP addon does not require CRM, SMS, or Helpdesk. Their contact
card features appear when the corresponding Odoo app/model is installed.

## Still to add

| Feature | Enterprise |
|---|---|
| Recordings stored in Google Cloud Storage (ours: attachments on the call) | 20 |
| Linphone set-up by QR code | 20 |
| Pull a call onto this device ("Switch here") | 20 |

## Not planned (belongs to the PBX or to paid Odoo services)

Odoo 20's hosted PBX (IVR menus, queues, voicemail, phone numbers/DIDs, call
flows, time conditions, music on hold) is Odoo's own telephony service; with
this module those are configured in Asterisk. AI transcription/summaries need
Odoo's paid AI service. Subscriptions is an Enterprise-only app.
