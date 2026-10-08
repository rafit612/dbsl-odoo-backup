<!-- source: https://docs.vapi.ai/telnyx.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Import number from Telnyx

> Import and troubleshoot your existing Telnyx phone numbers in Vapi, then enable outbound calling so your assistants or squads can use them to place calls.

## Overview

This guide shows you how to import your existing Telnyx phone numbers to the Vapi platform and enable outbound calling. Follow the steps below to use your Telnyx numbers with your assistants or squads.

## Prerequisites

* An active Telnyx account
* A Telnyx phone number
* A Telnyx API key

#### Open Phone Numbers

Open the [Dashboard](https://dashboard.vapi.ai) and select **Phone Numbers**.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/3471b687aef52a6ffc705b124ca5b24a698d6abcc9ad4d6971598c26c95dd8e1/static/images/phone-numbers/free-telephony/phone-numbers-create-button-dashboard.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095248Z&X-Amz-Expires=604800&X-Amz-Signature=46a38bfe9f1ad3a999ad56b84d1b5705f378bec9c4dcc81530a60337d9092d7d&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Choose the Telnyx import option

Select **Create Phone Number**, then choose **Import Telnyx** under **Phone Number Options**.

#### Enter the Telnyx number and API key

Enter the number, including its country code, in **Telnyx Phone Number**. Enter your key in **API Key** and, optionally, enter a descriptive **Label**. Then select **Import from Telnyx**.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/42cb7e100d4a78f1c118c84e71e05b7717b948ad442d0d2d3662f29c4275d5ea/static/images/quickstart/dashboard/import-telnyx-number-dashboard-current.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095248Z&X-Amz-Expires=604800&X-Amz-Signature=224120f332cf3a5478200cc9f939f7776611dd43a2ecb309c977286efcdadc7b&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

## Configuring outbound calling with Telnyx

To enable outbound calling with your imported Telnyx numbers, configure your Telnyx account:

#### Open Outbound Voice Profiles

Open the [Telnyx Portal](https://portal.telnyx.com/#/outbound-profiles) and select **Outbound Voice Profiles**.

#### Configure an Outbound Voice Profile

Create a profile or select the profile you want to use. Configure its allowed destinations and other calling limits as needed. For details, see Telnyx's [Outbound Voice Profiles documentation](https://developers.telnyx.com/docs/voice/sip-trunking/configuration/outbound-voice-profiles).

#### Add the Vapi connection

Select **Add connections/apps to profile**, then choose the connection used by Vapi.

#### Save your changes

Select **Save** to enable outbound calling for that connection.

> **Note**
>
> Without this configuration, outbound calling functionality will not work properly with your Telnyx numbers on the Vapi platform.

## Troubleshooting

### Distorted caller audio on some calls outside North America

On some calls outside North America, the native Telnyx integration may receive static or garbled audio from the person on the phone. Transcripts may be empty or fragmented.

Some of these call legs use G.711 A-law (PCMA), while the native Telnyx integration currently expects G.711 µ-law (PCMU). This codec mismatch can make the phone audio unintelligible.

Try these in order:

1. Switch your transcriber to Deepgram Nova-3. It may recover transcripts on some calls, but it does not fix the underlying audio, so recordings may remain distorted.
2. Ask Telnyx support whether they can make PCMU the preferred codec for the affected phone number or connection.
3. Try a US-based Telnyx phone number. It may negotiate PCMU and avoid the mismatch, but verify the result with a test call.
4. Use a phone number from another provider, such as [Twilio](/phone-numbers/import-twilio) or Vonage.
5. If you already use a SIP trunk, route the number through it instead of the native Telnyx integration. This uses a different media path and may avoid the issue. See the [Telnyx SIP integration](/advanced/sip/telnyx).

> **Note**
>
> Browser-based web calls use a separate WebRTC media path rather than the native Telnyx media-streaming path. A successful web call does not rule out this issue on a Telnyx phone call.
