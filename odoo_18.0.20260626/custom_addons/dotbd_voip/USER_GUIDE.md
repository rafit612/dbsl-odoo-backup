# Dot BD VoIP — Odoo 20 user and administrator guide

This guide covers the Odoo addon. For a separately hosted Asterisk/middleware setup, see [`pbx/middleware/README.md`](pbx/middleware/README.md). For a direct Asterisk installation, see [`pbx/asterisk/README.md`](pbx/asterisk/README.md).

## 1. Install and grant access

1. Place `dotbd_voip` in an Odoo addons path and update the Apps list.
2. Install **VoIP Phone for Community (Softphone + Grandstream Desk Phone)** in the Odoo 20 database.
3. Assign staff the module's VoIP user access. Assign supervisors the VoIP manager access to manage configuration, recordings, providers and dashboard.
4. For real browser calling, serve Odoo over HTTPS and confirm the browser can access the microphone and speaker.

The addon depends on Odoo's mail, phone validation, SMS, CRM and Sales modules. It does not provision SIP carrier service or an Asterisk host by itself.

## 2. Connect a PBX provider

Open **Phone → Configuration → PBX Providers** and create a provider:

- Choose **Demo** to explore the softphone without contacting a PBX.
- Choose **Production** for live calling. Enter the PBX secure WebSocket URL (usually `wss://host:port/ws`) and SIP domain.
- Configure optional STUN servers and provider options when your network design requires them.
- For a managed PBX, use **Middleware Pairing**: enter the portal URL and one-time pairing token, choose the refresh interval, and select **Connect Middleware**. The Odoo provider connection details are filled after successful pairing. Use **Sync Middleware** to request an immediate configuration/audio refresh.

A browser softphone PBX must support SIP over secure WebSocket and WebRTC media. Firewall, certificate, NAT and codec configuration must match the PBX and carrier. Do a real test call in each direction before enabling staff usage.

## 3. Configure users and desk phones

For browser softphone users, open **Settings → Users & Companies → Users**, select a user, then open **Preferences → VoIP**. Select the call method and provider, and set that user's SIP extension and password. Extension credentials must match the PBX. Review microphone permission and device selection in the browser.

For Grandstream GXP desk phones, use **Phone → Configuration → Desk Phones** to register the handset details and call-event URLs. Assign the desk phone to the appropriate user/provider. Verify the phone can register and that its event URLs can reach Odoo.

If using a managed Asterisk provider, a manager can select **Set Up Active Users** from the PBX provider form to allocate extensions for active internal users. Review the generated user assignments before production use.

## 4. Configure call handling

Open **Settings → Phone** or **Phone → Configuration → Settings**. The available switches cover call logging, recording and retention, inbound support routing, internal/approved external transfer, IVR, greetings, customer requests, dashboard, AI assistance and outbound automation. Enable only the functions you have configured and tested.

Additional records are managed from **Phone → Configuration**:

- **Call Outcomes:** labels agents use when closing call activity.
- **Support Departments:** departments and staff used by the configured support flow.
- **Caller Menus (IVR):** language/topic choices, menu prompts and destinations.
- **AI and IVR Languages:** enabled languages and the corresponding provider language settings.
- **Greetings and Call Audio:** reusable welcome, waiting and other prompt audio.
- **AI Knowledge and Policy / AI Support and Quotation Policies:** company guidance for enabled AI workflows.
- **AI Learning Memory / Import / Export AI Memory:** maintain the data exposed to the configured assistant.
- **AI Quotation Rules:** product and quotation constraints used by supported AI sales actions.

Call recordings can be enabled with an announcement and automatic deletion policy under Phone settings. Odoo-stored recordings are the canonical records. If the managed middleware is used, it may temporarily retain an Asterisk spool copy subject to its documented retention window.

## 5. Configure AI providers

Open **Phone → Configuration → AI Providers**. Create a profile with provider credentials, the provider's enabled models, the jobs those models may handle, language/voice options, and any provider-specific identifiers. Protect API keys and restrict configuration access to managers. Open **AI Token Usage** to review available provider/model usage data.

A provider marked Ready only means its local configuration passes the module's checks; it does not guarantee upstream quota, model availability, phone routing, or successful media. Configure compatible models for each intended job and make a test request/call. Providers may expose different usage metrics, and charges or quotas are set by each provider.

## 6. Customer support, transfers and business workflows

Inbound call routing depends on the PBX trunk, dialplan, provider settings and the Odoo support configuration. Set the inbound agents/departments, wait audio and timeouts that apply to your setup. Optional external transfers are restricted to manager-approved destinations and require carrier/PBX permission to dial those numbers.

When enabled and configured, AI workflows can look up supported Odoo customer/product/invoice/calendar data and can prepare selected CRM/Sales actions under configured policies. Confirm which actions are enabled in Phone settings and define policies before allowing callers to use them. The module's AI is not a substitute for checking permissions, provider availability or business data quality.

Automated quotation/order, delivery and invoice calls are administered under **Phone → Automated Outbound Calls**. Review the call status, phone number, script, schedule and generated audio before retrying a failed item. Calling-hour rules and PBX/provider capacity affect when calls can be placed. Avoid duplicate jobs and use the call record's completion/cancel controls according to your workflow.

## 7. Voice campaigns

Open **Phone → Voice Campaigns** and create a campaign. Choose the campaign language, recorded or generated audio mode, response mode, and recipients. Only contacts with recorded marketing-call consent are eligible; opt-outs, duplicate numbers, invalid numbers and recipients without consent are recorded as excluded. Prepare audio and review it before queuing.

The campaign report includes queued, excluded, answered, connected-duration, playback-completed, failed and keypad response results when available from the configured PBX. Connected duration and playback events are not proof of human listening. Campaigns use your PBX/carrier and may incur separate call charges.

## 8. Day-to-day screens

- **Calls:** search and review inbound/outbound call activity, linked records, outcomes and notes.
- **Recordings:** manager access to Odoo-stored recording entries and playback.
- **Customer Requests:** follow-up requests created by supported call flows.
- **Call Center Dashboard:** manager KPIs and call activity reporting.
- **SMS Log:** review the SMS records routed through configured Odoo/SIP/SMS settings.
- **Automated Outbound Calls / Voice Campaigns:** follow-up call queue and campaign progress.

## 9. Production checklist and troubleshooting

Before go-live:

- Confirm each user has the intended extension, provider and call method.
- Check the PBX shows registered endpoints and a registered trunk where applicable.
- Verify inbound and outbound routing, two-way audio, caller ID, hold/transfer and call logging.
- Verify HTTPS/WSS certificates, RTP reachability, NAT and firewall rules from each network involved.
- Test voicemail/after-hours behavior, consent/recording notices and retention.
- Check provider quotas, API credentials and model/job eligibility. Keep a human support route available when AI is unavailable.
- Confirm campaign consent and calling-hour policies; use a small controlled audience first.

For **Extension does not exist**, check that the user extension is provisioned and that the dialplan/provider route recognizes it. For one-way/no audio, inspect RTP range, NAT/public address, firewall, browser microphone permission, codec compatibility and the relevant PBX logs. For a failed generated prompt, check that the selected speech model is enabled for speech generation, that its credentials/quota are valid and that the cached file is reachable to the PBX.

## 10. Costs and scope

The Odoo addon is listed at **US$149** under OPL-1. This price does not include Asterisk/PBX hosting, SIP trunk or telephone numbers, carrier minutes/SMS, AI provider usage, server costs, or optional middleware provisioning/support. Ask Dot BD Solutions for middleware and deployment assistance: [support@dotbdsolutions.com](mailto:support@dotbdsolutions.com).
