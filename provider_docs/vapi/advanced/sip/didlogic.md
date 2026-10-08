<!-- source: https://docs.vapi.ai/advanced/sip/didlogic.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# didlogic SIP integration

> Configure didlogic and Vapi for inbound calls, outbound calls, and SIP REFER transfers.

Connect your didlogic SIP trunk to Vapi so your assistants can receive and place phone calls. This guide covers outbound calling through didlogic, inbound routing to Vapi, and optional SIP REFER transfers.

For SIP trunking concepts and network requirements, see the [SIP trunking guide](/advanced/sip/sip-trunk).

> **Note**
>
> Use the Vapi dashboard, SIP hostname, and API resources for the region where your organization is hosted. This guide provides both US and EU SIP routing formats.

## Prerequisites

Before you begin, make sure you have:

* An active [didlogic account](https://didlogic.com/get-started?utm_source=vapi_docs) with a positive balance
* At least one purchased phone number in the didlogic customer portal
* An active didlogic SIP account
* A Vapi account and assistant

## Configure outbound calling

#### Create a didlogic SIP trunk credential

In the [Vapi dashboard](https://dashboard.vapi.ai), select your organization name, then go to **Settings → Integrations → SIP Trunk** and click **Configure New SIP Trunk**.

Configure the credential with your didlogic SIP account details:

* **Name:** A descriptive name, such as `didlogic`
* **IP Address / Domain:** A [didlogic regional SIP gateway](https://docs.didlogic.com/docs/guides/getting-started/outbound-calling#our-sip-gateways), such as `sip.nl.didlogic.net`
* **Username:** Your five-digit didlogic SIP username
* **Password:** Your didlogic SIP password

Save the credential and note its credential ID. You will use this ID when configuring inbound routing.

#### Import your didlogic phone number for outbound calling

To place outbound calls with the SIP trunk credential, the didlogic phone number must be available in Vapi. Go to [Phone Numbers](https://dashboard.vapi.ai/phone-numbers). If your didlogic number is not already listed, click **Create Phone Number** and select **BYO SIP Trunk Number**. If the number is already listed, open it to update its configuration.

Enter or confirm your didlogic phone number and select the didlogic credential in the **SIP Trunk Credential** dropdown. If the number will also receive inbound calls, assign the assistant that should answer them. Save the phone number.

## Configure inbound call routing

#### Open the didlogic destination settings

Sign in to the [didlogic customer portal](https://app.didlogic.com), go to **Purchased**, find the phone number you imported into Vapi, and click **Edit** in the **Destination** section.

#### Route the number to Vapi

Set **Destination Type** to **SIP URI**, then enter the URI for your Vapi region:

```text
# US organization
YOUR_PHONE_NUMBER@YOUR_CREDENTIAL_ID.sip.vapi.ai

# EU organization
YOUR_PHONE_NUMBER@YOUR_CREDENTIAL_ID.sip.eu.vapi.ai
```

Replace `YOUR_PHONE_NUMBER` with the didlogic number you imported and `YOUR_CREDENTIAL_ID` with the Vapi SIP trunk credential ID. Do not use a Vapi private API key in the SIP URI.

Click **Add** to save the destination.

## Test the integration

### Test outbound calling

1. In Vapi, select an assistant and the imported didlogic phone number.
2. Place a test call to a phone you can answer.
3. Verify that the call connects and displays the expected caller ID.

### Test inbound calling

1. Dial your didlogic phone number from an external phone.
2. Verify that Vapi receives the call and the assistant assigned to the number answers.

## Configure SIP REFER transfers

To transfer an active call through didlogic, ask your didlogic account manager to enable SIP REFER for your account.

> **Warning**
>
> didlogic may restrict SIP REFER transfers to other didlogic numbers. Confirm the supported destinations and required routing with your didlogic account manager.

#### Create a transfer tool

In Vapi, go to **Tools → Create Tool → Transfer Call**. Add a **SIP** destination and enter a URI in the following format:

```text
sip:+E164_NUMBER@YOUR_didlogic_GATEWAY
```

For example, `sip:+31203691111@sip.nl.didlogic.net`.

#### Configure and assign the tool

Add a customer message and destination description, keep **Blind Transfer** selected so the transfer uses SIP REFER, and save the tool. Add the transfer tool to your assistant and publish the assistant.
