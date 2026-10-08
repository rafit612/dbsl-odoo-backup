<!-- source: https://docs.vapi.ai/advanced/sip/twilio.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Twilio SIP Integration

> Connect a Twilio SIP trunk to Vapi for inbound and outbound calls, walking through the setup so your AI voice assistants can handle Twilio calls.

This guide walks you through setting up both outbound and inbound SIP trunking between Twilio and Vapi. The steps are quite similar for other telephony providers.

## Outbound Calls (Twilio to Vapi)

### Twilio Configuration

1. **Create Elastic SIP Trunk**

   Log in to your Twilio account and create a new trunk, assigning it a name, and adjusting the general settings as needed.

   ![Twilio SIP Trunk](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/e56a6e67e546296cdb02b7f6ad2a1dd378770db0b43c353cc3e64f1236ae5893/static/images/sip/sip-twilio-trunk.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095249Z&X-Amz-Expires=604800&X-Amz-Signature=3b472523d4ce697400c9d16b9edf40565c24a7b02c73370848b82ecc56027230&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

2. **Set Up Termination (Outbound Calls)**

   Configure the termination settings. The termination SIP URI is crucial as it will be used in later steps.

   ![Termination SIP URI](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/87c9ca9a5448e536330af3cc1db05570f0d3d51cfd55b08cd469d9f41e5a8aca/static/images/sip/sip-twilio-termination-uri.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095249Z&X-Amz-Expires=604800&X-Amz-Signature=959dcc991fda949ae629cd8dc7e607d67d8ebda90adb67c67176120bf220f896&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

   To allow your Elastic SIP Trunk to accept outbound requests, you need to whitelist IP addresses:

   ![IP Authentication](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/25b8885f48e89ccf3dd2e183227ba260faa565836e805fa53b06524c8b4e497b/static/images/sip/sip-twilio-ip-authentication.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095249Z&X-Amz-Expires=604800&X-Amz-Signature=5f5182635b16f68c8023777a04db4efafa9992d15cd4f7974cd2f60d0506d2ca&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

   Whitelist Vapi's SIP server static IPs for the Vapi region where your organization is hosted:

   | Region | SIP host         | IP addresses                       |
   | ------ | ---------------- | ---------------------------------- |
   | US     | `sip.vapi.ai`    | `44.229.228.186`, `44.238.177.138` |
   | EU     | `sip.eu.vapi.ai` | `63.182.83.170`                    |

   Ensure you whitelist the entire IP range as shown below:

   ![IP Whitelist 1](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/28fc4f67da31cdaa1c6d966771b589247e782d2e1bcaa5ff50c196c502b39e74/static/images/sip/sip-twilio-ip-1.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095249Z&X-Amz-Expires=604800&X-Amz-Signature=b6e5cb8e74b2b9afb7c6bacbf6b7365b1f65342dcf7b600f1331c3f9d35d42b1&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

   ![IP Whitelist 2](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/f454aefcc0e7a46a54b94390d9bdca2f7524f6ba4e392f39f2aab10dfe4fa214/static/images/sip/sip-twilio-ip-2.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095249Z&X-Amz-Expires=604800&X-Amz-Signature=cb36edfbb7a82838e15249a4e5370bfbc5e37a42481c2d2947fdce6d791d7253&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

3. **Purchase or Move Numbers to Elastic SIP Trunk**

   After creating the Elastic SIP trunk, purchase new numbers or move existing numbers to this trunk.

   ![Number Attachment](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/1e30eb19fd0a7d281fe9534466c4403e357602ecaceb34d4c328dce16c75fba4/static/images/sip/sip-twilio-number-attach.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095249Z&X-Amz-Expires=604800&X-Amz-Signature=0e164a2558ae0f131df986a5bf0452d54b341c13193ce1b29291398d6e01cd46&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

### Vapi Configuration

1. **Get your Vapi API key**

   Get a [Vapi API key](/security-and-privacy/api-keys) to authenticate the API requests in this guide.

2. **Create a SIP Trunk Credential**

   Use the following API call to create a SIP trunk credential. Configure the
   Twilio termination hostname as an outbound-only gateway. Configure Twilio's
   published signaling networks as separate inbound-only gateways.

   The example below uses a Dublin termination hostname with Twilio's Ireland
   and Frankfurt signaling networks:

   ```bash
   curl -X POST https://api.vapi.ai/credential \
   -H "Content-Type: application/json" \
   -H "Authorization: Bearer YOUR_VAPI_API_KEY" \
   -d '{
     "provider": "byo-sip-trunk",
     "name": "Twilio Trunk",
     "gateways": [
       {
         "ip": "YOUR_TRUNK_NAME.pstn.dublin.twilio.com",
         "port": 5060,
         "inboundEnabled": false,
         "outboundEnabled": true
       },
       {
         "ip": "54.171.127.192",
         "netmask": 30,
         "port": 5060,
         "inboundEnabled": true,
         "outboundEnabled": false
       },
       {
         "ip": "35.156.191.128",
         "netmask": 30,
         "port": 5060,
         "inboundEnabled": true,
         "outboundEnabled": false
       }
     ],
     "outboundLeadingPlusEnabled": true
   }'
   ```

   > **Warning**
   >
   > Replace the example hostname and networks with the values for your Twilio
   > trunk's selected edges. Add every primary and failover signaling network
   > that can originate calls. Use Twilio's current [Elastic SIP Trunking IP address list](https://www.twilio.com/docs/sip-trunking/ip-addresses) as the
   > source of truth.

   A termination hostname can be used for outbound routing because Vapi
   resolves it when placing a call. It cannot identify inbound traffic: Vapi
   must match the source of an incoming SIP request against a numeric IPv4
   network. The `netmask` value represents the CIDR prefix, so a `/30` network
   is configured as `"netmask": 30`.

   If you are adding inbound gateways to an existing credential, send a
   `PATCH /credential/YOUR_CREDENTIAL_ID` request with the complete `gateways`
   array, including the existing outbound gateway and the new inbound
   networks.

   Note the `id` (credentialId) from the response for the next step.

3. **Register Your Phone Number**

   Associate your Twilio number with the SIP trunk:

   ```bash
   curl -X POST https://api.vapi.ai/phone-number \
   -H "Content-Type: application/json" \
   -H "Authorization: Bearer YOUR_VAPI_API_KEY" \
   -d '{
     "provider": "byo-phone-number",
     "name": "Twilio SIP Number",
     "number": "YOUR_SIP_PHONE_NUMBER",
     "numberE164CheckEnabled": false,
     "credentialId": "YOUR_CREDENTIAL_ID"
   }'
   ```

   Note the phone number ID from the response for making calls.

4. **Make Outbound Calls**

   You can make outbound calls in two ways:

   **Using the Vapi Dashboard:**

   The phone number will appear in your dashboard. Select your assistant and enter the destination number you want to call.

   **Using the API:**

   ```bash
   curl --location 'https://api.vapi.ai/call/phone' \
   --header 'Authorization: Bearer YOUR_VAPI_API_KEY' \
   --header 'Content-Type: application/json' \
   --data '{
     "assistantId": "YOUR_ASSISTANT_ID",
     "customer": {
       "number": "DESTINATION_PHONE_NUMBER",
       "numberE164CheckEnabled": false
     },
     "phoneNumberId": "YOUR_PHONE_NUMBER_ID"
   }'
   ```

## Inbound Calls (Vapi to Twilio)

### Twilio Configuration

1. **Set Up Origination (Inbound Calls)**

   Navigate to the Origination section in your Twilio SIP Trunk settings.

   ![Origination Settings](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/b78c16024555e4d1db5cf31228da93aa9ee318113889234f72a6a6a52453eb00/static/images/sip/sip-twilio-origination.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095249Z&X-Amz-Expires=604800&X-Amz-Signature=842310b896a2b49c516ab99a72c9360a004b49a2f487901815b6763e4cbf8c05&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

   Add your Vapi SIP URI using the SIP host for your Vapi region:

   * US: `sip:YOUR_PHONE_NUMBER@<credential_id>.sip.vapi.ai`
   * EU: `sip:YOUR_PHONE_NUMBER@<credential_id>.sip.eu.vapi.ai`
   * TLS/SIPS: add port `5061` and `;transport=tls`, for example `sip:YOUR_PHONE_NUMBER@<credential_id>.sip.eu.vapi.ai:5061;transport=tls`

   `YOUR_PHONE_NUMBER` is your chosen SIP number that you will attach to this trunk.

   ![Origination Creation](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/2f12aa7c277e8dfd92e3737522692b8cb8f2544707f8f87a1cfdcece4fdc0d93/static/images/sip/sip-twilio-origination-creation.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095249Z&X-Amz-Expires=604800&X-Amz-Signature=8549e44b6ecf2a3c95b352ace1eb1d18ada4050c3fecf94194f2e89caf0a4a2a&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

### Vapi Configuration

1. **Create and Configure a Vapi Assistant**

   * Create an assistant following the steps in our [Phone Quickstart](/quickstart/phone#create-your-first-voice-assistant)
   * In the assistant settings, link it to the phone number you created

   Now when someone calls your Twilio number, the call will be routed to your Vapi assistant.

> **Note**
>
> If inbound calls do not reach Vapi, verify that the credential includes the
> numeric Twilio signaling networks for every origination edge you configured.
> Adding only the Twilio termination hostname enables outbound routing but does
> not allowlist inbound SIP traffic.
