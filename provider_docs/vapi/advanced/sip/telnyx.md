<!-- source: https://docs.vapi.ai/advanced/sip/telnyx.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Telnyx SIP integration

> Connect a Telnyx SIP trunk to Vapi for inbound and outbound calls, walking through the full setup so your AI voice assistants can handle calls.

Integrate your Telnyx SIP trunk with Vapi to enable your AI voice assistants to handle calls efficiently. This guide walks you through the complete setup process for both inbound and outbound calls.

#### Retrieve your Vapi private key

Get a [Vapi private API key](/security-and-privacy/api-keys) to authenticate the API requests in this guide.

#### Configure Telnyx for inbound calls

#### Create a SIP trunk

* Go to Voice / SIP Trunking / Create
* Select FQDN
* Click "Add FQDN"
* Select A record type
* Set FQDN to the SIP host for your Vapi region: `sip.vapi.ai` for US or `sip.eu.vapi.ai` for EU
* Port should be 5060 by default

#### Configure inbound settings

* Navigate to the Inbound tab of your SIP trunk
* Configure settings as shown:

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/9e8ea2ea66eb0e8d39f133cab0cc42a50ac85d342fd3e5e6a6af1b672e4444bb/static/images/sip/telynx-inbound.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095249Z&X-Amz-Expires=604800&X-Amz-Signature=86cde052b5582e2982edbe4b32c52e160facbb9b62470b4ab39314dcd57d906c&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Assign phone number

* Go to the Numbers tab
* Assign your acquired phone number to the SIP trunk

#### Configure SIP invite

* Go to Numbers, edit the number you'll be using
* Navigate to Voice settings
* Scroll down to find "Translated Number"
* Set this value to match your Vapi SIP URI

> **Info**
>
> You can get your Vapi SIP URI when you create a new SIP number through the **Phone Numbers** tab in the Vapi dashboard. The URI will look like:
>
> \
>
>
> `sip:<your-unique-id>@sip.vapi.ai` for US or `sip:<your-unique-id>@sip.eu.vapi.ai` for EU

*This setting modifies the SIP Invite so invites are correctly routed to your Vapi SIP URI.*

#### Configure Telnyx for outbound calls

#### Set up outbound authentication

* Go to Voice / SIP Trunking / Authentication and routing
* Scroll down to "Outbound calls authentication"
* Create a new credential for Vapi to use

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/71d1ec84703615cb6179c5402e5ebaa2556bec778597d272451fe89ebc5a1ad9/static/images/sip/telynx-outbound-auth.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095249Z&X-Amz-Expires=604800&X-Amz-Signature=7d125745eafa3bddb49b486cafe9b60e344996b6722b64cd92662e5fc7f3706c&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Create outbound voice profile

* Go to Voice / Outbound Voice Profiles
* Create a new profile
* Name it appropriately
* Configure desired destinations
* Leave default configuration settings
* Assign your SIP trunk
* Complete setup
  Alternatively, go to your SIP trunk / Outbound tab and select your newly created outbound voice profile.

#### Configure outbound settings

* Choose the country you'll be making most calls to
  *We recommend creating a separate SIP Trunk for each country you aim to be making most calls to.*

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/24b52a91e883b796e9f81b1f2adc28dddd4eec544a447f91860509ff95731ea2/static/images/sip/telynx-outbound-settings.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095249Z&X-Amz-Expires=604800&X-Amz-Signature=b717e7e0d3a97512d2ffd91ca89b356b7b29fb1438b4452e4dfab15d922a618d&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Add your Telnyx SIP credentials to Vapi

Use the Vapi API to create a SIP trunk credential:

> **Warning**
>
> Use IP addresses in `gateways`. FQDNs like `sip.telnyx.com` return a `400 Bad Request`.

```bash
curl -X POST https://api.vapi.ai/credential \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_VAPI_PRIVATE_KEY" \
  -d '{
    "provider": "byo-sip-trunk",
    "name": "Telnyx Trunk",
    "gateways": [
      {
        "ip": "192.76.120.10",
        "inboundEnabled": true
      },
      {
        "ip": "64.16.250.10",
        "inboundEnabled": true
      }
    ],
    "outboundAuthenticationPlan": {
      "authUsername": "YOUR_SIP_USERNAME",
      "authPassword": "YOUR_SIP_PASSWORD",
      "sipRegisterPlan": {
        "realm": "sip.telnyx.com"
      }
    }
  }'
```

Replace `YOUR_VAPI_PRIVATE_KEY`, `YOUR_SIP_USERNAME`, and `YOUR_SIP_PASSWORD` with your actual credentials.
Replace the gateway IPs with the Telnyx gateway IPs assigned to your trunk.
Set `inboundEnabled` to `false` if you only need outbound calls.
If successful, the response will include an `id` for the created credential, which you'll use in the next step.

#### Add your phone number to Vapi

Associate your phone number with the SIP trunk in Vapi:

```bash
curl -X POST https://api.vapi.ai/phone-number \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_VAPI_PRIVATE_KEY" \
  -d '{
    "provider": "byo-phone-number",
    "name": "Telnyx SIP Number",
    "number": "YOUR_PHONE_NUMBER",
    "numberE164CheckEnabled": false,
    "credentialId": "YOUR_CREDENTIAL_ID"
  }'
```

Replace `YOUR_VAPI_PRIVATE_KEY`, `YOUR_PHONE_NUMBER`, and `YOUR_CREDENTIAL_ID` with your actual details.

#### Assign your voice assistant to handle calls

* In your Vapi dashboard, go to the **Build** section and select **Phone Numbers**
* Click on your **Telnyx Number**
* In the **Inbound Settings** section, assign your voice assistant to handle incoming calls
* In the **Outbound Form** section, assign your voice assistant to handle outgoing calls

#### Make outbound calls

To initiate outbound calls through your Telnyx SIP trunk:

```bash
curl --location 'https://api.vapi.ai/call/phone' \
  --header 'Authorization: Bearer YOUR_VAPI_PRIVATE_KEY' \
  --header 'Content-Type: application/json' \
  --data '{
    "assistantId": "YOUR_ASSISTANT_ID",
    "customer": {
      "number": "CUSTOMER_PHONE_NUMBER",
      "numberE164CheckEnabled": false
    },
    "phoneNumberId": "YOUR_PHONE_ID"
  }'
```

Replace all placeholder values with your actual information.

By following these steps, your Telnyx SIP trunk will be fully integrated with Vapi, allowing your AI voice assistants to manage calls effectively.
