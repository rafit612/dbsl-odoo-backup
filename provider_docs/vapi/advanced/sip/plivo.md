<!-- source: https://docs.vapi.ai/advanced/sip/plivo.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Plivo SIP Integration

> Connect a Plivo SIP trunk to your Vapi agents for inbound and outbound calls, covering trunk setup and routing between Plivo and Vapi.

## Overview

For a general introduction to SIP trunking with Vapi (concepts and architecture), see our [SIP Trunking Guide](../sip-trunk.mdx).

This guide shows you how to connect your Plivo SIP trunk to your existing Vapi agents. It covers:

* Step-by-step configuration of Plivo and Vapi for SIP trunking (outbound and inbound)
* How to register and associate your Plivo phone numbers with Vapi
* How to make outbound calls using the Vapi API and dashboard
* How to assign Plivo numbers for inbound call routing through Vapi

## Prerequisites

* [A Plivo account](https://console.plivo.com/accounts/request-trial/)
* Admin access to your Plivo and PBX/SIP trunk configuration
* A phone number you want to connect to Vapi via Plivo

> **Warning**
>
> Indian phone numbers cannot be used with Plivo on Vapi due to TRAI regulations. These regulations require SIP termination to occur via an Indian server, which Vapi does not currently support.

## Get Started

#### Outbound (Vapi to user)

## Plivo Configuration

#### Login to Plivo Console

[Access the Plivo console](https://console.plivo.com/accounts/login/).

#### Create IP Access Control List

1. **Navigate to:**
   `Zentrunk (SIP) → Outbound Trunks → IP Access Control List → Create New IP Group`

2. **Fill out the form:**

* **Name:** Enter a descriptive name (for example, `VAPI-IP-Group`).
* **IP Address List:** Add each IP address for the Vapi region where your organization is hosted:

| Region | IP addresses                             |
| ------ | ---------------------------------------- |
| US     | `44.229.228.186/32`, `44.238.177.138/32` |
| EU     | `63.182.83.170/32`                       |

3. **Click** **Create ACL** to save.

![Plivo IP Access Control List](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/d7ee83c7d867da098109e4295ee3b7b3b7856739b2f7f2dd39309dd00f505176/static/images/sip/sip-plivo-ip-acl.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=d0b1a33e9860f6da6404b9084cd0c0a917aa4a848ccf2f8359b59f2dc2db2a72&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Create Outbound Trunk

1. **Navigate to:**
   `Zentrunk (SIP) → Outbound Trunks → Trunks → Create New Outbound Trunk`

2. **Fill out the form:**

* **Trunk Name:** Enter a descriptive name (for example, `Vapi-Outbound-Trunk`).
* **IP Access Control List:** Select the IP ACL created in the previous step.

3. **Click** **Create Trunk** to save.

![Create New Outbound Trunk](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/922d8f34398eaf5c25cac9d8af0cb6c2b18742247c24751a1130371a3bd15c35/static/images/sip/sip-plivo-outbound-trunk.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=89f0452c6063ea25a4ce6621a0a145ab0581416a5e10d2071807e6940e2f8601&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Note Your Termination SIP Domain

After creating the trunk, locate the **Termination SIP Domain** in the trunk details page. It will look something like:
`12700668357XXXXXX.zt.plivo.com`
![Termination SIP Domain](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/6424e9d7e36ec9b9efbac42cec5b94a21870224e326d490f105ba152cd012198/static/images/sip/sip-plivo-termination-sip-domain.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=300fbfdb74eb8215b3598cd6a5c8ee644f11e0344dd460438b3420b5b749f4a4&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

**You will need this value when configuring your SIP trunk in Vapi.**

#### Purchase a Phone Number

Navigate to:
`Numbers → Buy a new number`

Once purchased, note down your new phone number. You will associate this number with your SIP trunk in a later step.

![Buy Phone Number](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/4795bc7d3693bde5e24ef46846e01bbb6dff66904c5f7636c201797508451b88/static/images/sip/sip-plivo-buy-phone-number.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=7686d5eacb4ef61c34f21c3f2cb07041028018c03ff6b74b42c9db77a7cd286c&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

## Vapi Configuration

#### Get your Vapi API key

Get a [Vapi API key](/security-and-privacy/api-keys) to authenticate the API requests in this guide.

#### Create a SIP Trunk Credential

1. Copy the following API call.
2. Replace `YOUR_PLIVO_TERMINATION_SIP_DOMAIN` with your actual Plivo Termination SIP Domain (for example, `12700668357XXXXXX.zt.plivo.com`).

```bash
curl -X POST https://api.vapi.ai/credential \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_VAPI_PRIVATE_API_KEY" \
  -d '{
    "provider": "byo-sip-trunk",
    "name": "PLIVO Trunk",
    "gateways": [
      {
        "ip": "YOUR_PLIVO_TERMINATION_SIP_DOMAIN",
        "inboundEnabled": false
      }
    ]
  }'
```

3. You'll receive a response like the one below. Note the `id` (credentialId) for the next step.

```json
{
  "id": "d293b924-f68d-4cbc-850f-xxxxxxxxxxxxxxx",
  "orgId": "424acf80-dbea-4015-ace8-0f3924e6000xxxx",
  "provider": "byo-sip-trunk",
  "createdAt": "2025-05-05T16:38:08.815Z",
  "updatedAt": "2025-05-05T16:38:08.815Z",
  "gateways": [
    {
      "ip": "1856282236xxxxxxxxxxx.zt.plivo.com",
      "inboundEnabled": false
    }
  ],
  "name": "PLIVO Trunk"
}
```

#### Register Your Phone Number

1. Associate your Plivo number with the SIP trunk. Replace `YOUR_PLIVO_PHONE_NUMBER` and `YOUR_CREDENTIAL_ID` with the numbers from previous steps.

```bash
curl -X POST https://api.vapi.ai/phone-number \
-H "Content-Type: application/json" \
-H "Authorization: Bearer YOUR_VAPI_PRIVATE_API_KEY" \
-d '{
  "provider": "byo-phone-number",
  "name": "PLIVO SIP Number",
  "number": "YOUR_PLIVO_PHONE_NUMBER",
  "numberE164CheckEnabled": false,
  "credentialId": "YOUR_CREDENTIAL_ID"
}'
```

2. Your response will look like this, note the phone number ID from the response for making calls.

```bash
{
  "id": "eba2fb13-259f-4123-abfa-xxxxxxxxxxxxxxx",
  "orgId": "489ea344-c56f-4243-8723-b28362cd5a5c",
  "number": "1833684XXXX",
  "createdAt": "2025-03-05T18:31:30.389Z",
  "updatedAt": "2025-03-05T18:31:30.389Z",
  "name": "PLIVO SIP Number",
  "credentialId": "a2c815b8-03f4-40f5-813c-xxxxxxxxxxxx",
  "provider": "byo-phone-number",
  "numberE164CheckEnabled": false,
  "status": "active"
}
```

#### Create a Vapi Assistant

1. [Follow this guide to create an assistant](/quickstart/phone#create-your-first-voice-assistant)
2. Note your Assistant ID for making calls.

#### Make Outbound Calls

[**Using the API**](/calls/outbound-calling)

```bash
curl --location 'https://api.vapi.ai/call/phone' \
--header 'Authorization: Bearer YOUR_VAPI_PRIVATE_API_KEY' \
--header 'Content-Type: application/json' \
--data '{
  "assistantId": "29d47d31-ba3c-451c-86ce-xxxxxxxxx",
  "customer": {
    "number": "9199437XXXXX",
    "numberE164CheckEnabled": false
  },
  "phoneNumberId": "eba2fb13-259f-4123-abfa-xxxxxxxxxxx"
}'
```

[**Using the Vapi Dashboard**](/quickstart/phone#try-outbound-calling)

1. Select your Assistant
2. Enter the phone number of the user you want to call
   ![VAPI Dashboard Call](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/4fd8d7557daa4f1f0f97ac4f1e9155a13f7737539b53608daea586e974ddd8c7/static/images/sip/sip-plivo-vapi-dashboard-call.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=14ee672a35265486ea0aac016ad1af461fbd19a59b7bb2a12fbffd74db32ada7&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Inbound (user to Vapi)

## Plivo Configuration

#### Login to Plivo Console

[Access the Plivo console](https://console.plivo.com/accounts/login/).

#### Create Origination URI

1. **Navigate to:**
   `Zentrunk (SIP) → Inbound Trunks → Origination URI → Create New IP URI`

2. **Fill out the form:**

* **Name:** Enter a descriptive name (for example, `Vapi Inbound`).
* **URI:** Enter the origination URI for your Vapi region: `sip.vapi.ai;transport=udp` for US or `sip.eu.vapi.ai;transport=udp` for EU.

3. **Click** **Create URI** to save.

![Create New IP URI](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/7b8614f932d114c9395cb3e137f7024f3bbdefc8fb735968e70d12d46abd96cc/static/images/sip/sip-plivo-create-new-ip-uri.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=8aaeb4ef2d425e01f41714f99844e3373730931a4f98381c6d529175fe976040&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Create Inbound Trunk

1. **Navigate to:**
   `Zentrunk (SIP) → Inbound Trunks → Trunks → Create New Inbound Trunk`

2. **Fill out the form:**

* **Trunk Name:** Enter a descriptive name (for example, `Vapi Inbound Trunk`).
* **Primary URI:** Select the URI created in the previous step.

3. **Click** **Create Trunk** to save.

![Create New Inbound Trunk](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/5f3ee992ae7a82706ecc03219116479d4ff0bce8a8d400919827889a530632fa/static/images/sip/sip-plivo-create-new-inbound-trunk.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=52311efd8080e29a08f03953c6f081cb4fed89a56d883282e71798067a582c9c&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Attach Phone Number to Inbound Trunk

1. **Navigate to:**
   `Phone Numbers → Select your purchased number`

2. **Configure the number:**

* In the **Application** dropdown, select **Zentrunk**.
* In the **Zentrunk** dropdown, select your inbound trunk.

3. **Click** **Save** to apply changes.

![Attach Number to Inbound Trunk](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/e262942db84427a37602efda295bc34a921172a2b9ccb75f78b0bde8cec46f79/static/images/sip/sip-plivo-attach-number-to-inbound-trunk.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095250Z&X-Amz-Expires=604800&X-Amz-Signature=7a439efc739fa8a3546bde0c341b9ed07c5ac7c64c082cc7722caa984ef8e1ab&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

## Vapi Configuration

#### Get your Vapi API key

Get a [Vapi API key](/security-and-privacy/api-keys) to authenticate the API requests in this guide.

#### Create an Inbound SIP Trunk Credential

```bash
curl -X POST https://api.vapi.ai/credential \
-H "Content-Type: application/json" \
-H "Authorization: Bearer YOUR_VAPI_PRIVATE_API_KEY" \
-d '{
  "provider": "byo-sip-trunk",
  "name": "PLIVO Inbound Trunk",
  "type": "inbound"
}'
```

Note the `id` (credentialId) from the response for the next step.

#### Register Your Phone Number

```bash
curl -X POST https://api.vapi.ai/phone-number \
-H "Content-Type: application/json" \
-H "Authorization: Bearer YOUR_VAPI_PRIVATE_API_KEY" \
-d '{
  "provider": "byo-phone-number",
  "name": "PLIVO SIP Inbound Number",
  "number": "1833684XXXX",
  "numberE164CheckEnabled": false,
  "credentialId": "a2c815b8-03f4-40f5-813c-xxxxxxxxxxxx"
}'
```

## Errors

* **Codec Support:** Limit trunk codecs to G.711 µ‑law and A‑law only. Other codecs are not supported by Plivo SIP trunks.
* **SIP REFER Not Supported:** Plivo SIP trunks do not accept SIP REFER for call transfers.
* **Origination URI Already Exists:** This was previously an error on Plivo's side and has been fixed.
