<!-- source: https://docs.vapi.ai/advanced/sip/amazon-chime.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Amazon Chime SDK SIP Integration

> Integrate Amazon Chime SDK Voice Connector with Vapi for inbound and outbound SIP trunking, connecting an AI assistant to a phone number without Lambda logic.

This guide walks you through setting up both outbound and inbound SIP trunking between Amazon Chime SDK and Vapi using a Voice Connector.

This is a **Voice Connector-only** integration — inbound and outbound calls work with no Lambda functions or custom logic required. Vapi handles the AI assistant entirely. This approach is best for straightforward AI assistants on a phone number where no additional integration is needed.

> **Note**
>
> This integration does not support passing custom SIP headers, metadata, or enriched escalation data (e.g., human transfer with SIP header context). For those use cases, use a **SIP Media Application** with **CallAndBridge** instead.

## Prerequisites

* An AWS account with access to the [Amazon Chime SDK console](https://console.aws.amazon.com/chime-sdk/)
* A Vapi account with a [private API key](/security-and-privacy/api-keys)
* AWS CLI configured, or access to the Chime SDK console
* A phone number provisioned in Amazon Chime SDK (or the ability to order one)
* A Vapi assistant already created (for inbound calls)

## Outbound calls (Chime SDK to Vapi)

### Chime SDK configuration

#### Create a Voice Connector

In the Amazon Chime SDK console, navigate to **Voice Connectors** and create a new one.

Configure the following settings:

* **Encryption:** Enabled (default)
* **Network Type:** IPV4\_ONLY

![Create Voice Connector](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/079751a13d00910c8f5a893b9e3722b1843c6303a9ed3bd3dbd3f2ce26ba5c4b/static/images/sip/sip-chime-create-voice-connector.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=74419aee5563f21263090135b60f62960811ff666eeded839860f659acd50d2c&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

Save the **Outbound host name** from the Voice Connector details — you need it when configuring the Vapi SIP trunk.

#### Enable termination and whitelist Vapi IPs

Navigate to the **Termination** tab of your Voice Connector and enable it.

Add Vapi's static IP addresses for your Vapi region to the allowed host list:

![Whitelist IP 1](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/83d0e367769bc3354aa4805c3cd1abf08deca60db2d6d3c9d7b90612c86650b0/static/images/sip/sip-chime-ip-1.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=cb70fc3698a4c519cbe32074a223263ad5f165d2f3519424a8964f628aeecdfd&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

![Whitelist IP 2](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/e61824285a3811d7166e151f33177d81a33c095baaa058f065a9bd87e346b4c9/static/images/sip/sip-chime-ip-2.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=e2e35e9fd1d64edc20235f519f385aa1640e79d5156db2109ffc2a3747c8db0e&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

| Region | IP addresses                             |
| ------ | ---------------------------------------- |
| US     | `44.229.228.186/32`, `44.238.177.138/32` |
| EU     | `63.182.83.170/32`                       |

#### Configure calling plan

In the **Termination** tab, scroll to the calling plan section and select the countries you want to allow outbound calls to.

#### Create credentials

Still in the **Termination** tab, create a new credential with a username and password. Save these credentials — you need them for the Vapi SIP trunk configuration.

![Create Credential](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/a75ec5f4078c75e53ecc4c4645963e2010c77b6bacb35fcc0deeb849cdd16fe2/static/images/sip/sip-chime-create-credential.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=8af5ef090d60f29f0611f4b97751a94049f7d04f1e78098d04ff479e8d0c7f28&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Assign phone numbers

Navigate to the **Phone numbers** tab and click **Assign from inventory** to attach a phone number to this Voice Connector.

![Phone Numbers Tab](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/496857f7b7fe199b06c4e67ef4c8f46e26b780bf0b37b8732af8dc0ed2bebf50/static/images/sip/sip-chime-phone-number.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=9b012c51a428afa4b5e03f3855ca95569c5c89086b1a775de2947d13b11128e3&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

Select the phone number you want to assign and confirm.

![Assign Phone Number](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/1a40ef739c5c2bd2df3ef4f5a12e6dd41cb87a906016290ab9bd58bae38ee808/static/images/sip/sip-chime-assign-phone-number.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=c0f421bdec8e2e3ffe6f4961e15c4cb1b5f1a6820e973bc129ad8cb1deb6e0cf&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

> **Tip**
>
> If you don't have any phone numbers in your inventory, order them from **Amazon Chime SDK → Phone Number Management → Orders → Provision Phone Numbers**.

### Vapi configuration

#### Get your Vapi API key

Get a [Vapi API key](/security-and-privacy/api-keys) to authenticate the API requests in this guide.

#### Create a SIP trunk credential

Use the following API call to create a SIP trunk credential. Replace the placeholders with your Chime SDK Voice Connector details:

```bash
curl -X POST https://api.vapi.ai/credential \
-H "Content-Type: application/json" \
-H "Authorization: Bearer YOUR_VAPI_API_KEY" \
-d '{
  "provider": "byo-sip-trunk",
  "name": "Chime SDK Trunk",
  "outboundLeadingPlusEnabled": true,
  "outboundAuthenticationPlan": {
    "authUsername": "YOUR_CHIME_CREDENTIAL_USERNAME",
    "authPassword": "YOUR_CHIME_CREDENTIAL_PASSWORD"
  },
  "gateways": [
    {
      "ip": "YOUR_CHIME_OUTBOUND_HOSTNAME",
      "outboundEnabled": true,
      "outboundProtocol": "tls/srtp",
      "inboundEnabled": false,
      "optionsPingEnabled": true
    }
  ]
}'
```

Note the `id` (credential ID) from the response for the next step.

> **Note**
>
> The `outboundProtocol` must be set to `tls/srtp` when encryption is enabled on the Voice Connector (the default).

#### Register your phone number

Associate your Chime SDK phone number with the Vapi SIP trunk:

```bash
curl -X POST https://api.vapi.ai/phone-number \
-H "Content-Type: application/json" \
-H "Authorization: Bearer YOUR_VAPI_API_KEY" \
-d '{
  "provider": "byo-phone-number",
  "name": "Chime SDK SIP Number",
  "number": "YOUR_CHIME_PHONE_NUMBER",
  "numberE164CheckEnabled": true,
  "credentialId": "YOUR_CREDENTIAL_ID"
}'
```

Note the phone number ID from the response for making calls.

> **Note**
>
> The phone number must be in E.164 format (e.g., `+18312168445`).

#### Make outbound calls

You can make outbound calls in two ways:

**Using the Vapi Dashboard:**

The phone number appears in your dashboard. Select your assistant and enter the destination number you want to call.

**Using the API:**

```bash
curl -X POST https://api.vapi.ai/call/phone \
-H "Content-Type: application/json" \
-H "Authorization: Bearer YOUR_VAPI_API_KEY" \
-d '{
  "assistantId": "YOUR_ASSISTANT_ID",
  "customer": {
    "number": "DESTINATION_PHONE_NUMBER",
    "numberE164CheckEnabled": false
  },
  "phoneNumberId": "YOUR_PHONE_NUMBER_ID"
}'
```

## Inbound calls (Chime SDK to Vapi)

For inbound calls, a caller dials your Chime SDK phone number. The Voice Connector routes the call to Vapi through its origination settings — no Lambda or SIP Media Application required:

```mermaid
graph LR
  A[Caller] --> B[Chime Phone Number]
  B --> C[Voice Connector]
  C --> D[Regional Vapi SIP host]
  D --> E[Vapi AI Assistant]
```

### Vapi configuration

#### Create a SIP trunk credential

Vapi needs to know which IP addresses are allowed to send SIP traffic to it. Since the Voice Connector originates calls from its regional signaling IPs, you must register those IPs as a BYO SIP trunk credential in Vapi.

Look up the **SIP signaling subnet** for your Voice Connector's region from the [Chime SDK Voice Connector network configuration docs](https://docs.aws.amazon.com/chime-sdk/latest/ag/network-config.html).

Create the credential via the Vapi API:

```bash
curl -X POST https://api.vapi.ai/credential \
-H "Content-Type: application/json" \
-H "Authorization: Bearer YOUR_VAPI_API_KEY" \
-d '{
  "provider": "byo-sip-trunk",
  "name": "Amazon Chime SDK Trunk",
  "gateways": [
    {
      "ip": "YOUR_VOICE_CONNECTOR_SIGNALING_IP",
      "netmask": 24,
      "inboundEnabled": true,
      "outboundEnabled": false,
      "outboundProtocol": "tls/srtp",
      "optionsPingEnabled": true
    }
  ]
}'
```

Replace the `ip` and `netmask` with the values for your Voice Connector's region. For example:

* **US West (Oregon):** `99.77.253.0` with netmask `24`
* **US East (N. Virginia):** `3.80.16.0` with netmask `23`

Set `outboundProtocol` to `tls/srtp` if your Voice Connector has encryption enabled (the default), or `udp` if not.

Save the returned `id` — this is your **Credential ID** used in the following steps.

#### Register a phone number and assign your assistant

Register your Chime SDK phone number in Vapi, linking it to the credential and your assistant:

```bash
curl -X POST https://api.vapi.ai/phone-number \
-H "Content-Type: application/json" \
-H "Authorization: Bearer YOUR_VAPI_API_KEY" \
-d '{
  "provider": "byo-phone-number",
  "name": "Chime SDK Number",
  "number": "YOUR_CHIME_PHONE_NUMBER",
  "numberE164CheckEnabled": true,
  "credentialId": "YOUR_CREDENTIAL_ID",
  "assistantId": "YOUR_ASSISTANT_ID"
}'
```

> **Warning**
>
> The `number` field must exactly match the E.164 phone number assigned to your Voice Connector (e.g., `+18312168445`). Inbound calls will fail to route if the numbers don't match.

### Chime SDK configuration

#### Configure origination on the Voice Connector

Navigate to your Voice Connector's **Origination** tab and set **Origination status** to **Enabled**.

![Enable Origination](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/02630d58f727e1f575200fba56fbb579864a93f1990cd0aea5b765d4eb4c92c5/static/images/sip/sip-chime-enable-origination.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=8ada7bf27bd24a5618989046d2f8f21bdf6251c3c1c89513c3441e2c77b78369&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

Click **New** to add an inbound route pointing to Vapi's SIP server for your region:

* **Host (US):** `YOUR_CREDENTIAL_ID.sip.vapi.ai`
* **Host (EU):** `YOUR_CREDENTIAL_ID.sip.eu.vapi.ai`
* **Port:** `5061` (for encrypted connections)
* **Protocol:** TCP

![Create Inbound Route](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/27d0e60ee692c205354ea6562b70e02dcdb079967ba9d265fb278357f3d63de5/static/images/sip/sip-chime-create-inbound-route.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=828946b628a7995169d4e0f3eca3f366dd0af0e72829b1d9d9d46371d5aeb7c6&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Test the integration

Call your Chime SDK phone number from any phone. The call routes through the Voice Connector's origination settings to your regional Vapi SIP host, where your Vapi assistant answers.

To debug issues, enable **SIP logging** on the Voice Connector (under the **Logging** tab) for detailed SIP message traces.

## Next steps

Now that you have Amazon Chime SDK SIP trunking configured:

* **[SIP trunking overview](/advanced/sip/sip-trunk):** Learn more about SIP trunk concepts and configuration options.
* **[Networking and firewall](/advanced/sip/sip-networking):** Review network requirements and firewall rules.
* **[Troubleshoot SIP trunk credential errors](/advanced/sip/troubleshoot-sip-trunk-credential-errors):** Debug common SIP integration issues.
