<!-- source: https://docs.vapi.ai/phone-numbers/import-twilio.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Import number from Twilio

> Import a new or existing Twilio phone number into Vapi so your assistants can place and receive calls on it as you scale to other telephony providers.

## Overview

As you scale your agents, you may want to use other telephony providers, like Twilio. In this guide, you'll learn how to add a new or existing Twilio number to Vapi.

## Prerequisites

* [A Twilio account](https://console.twilio.com/)
* A Twilio phone number
* Your Twilio Account SID and Auth Token

## Get started

#### Buy a Twilio phone number (if needed)

If you do not have a Twilio phone number, purchase one from the **Buy a number** section of the Twilio Console.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/73deec9440823dd0c87dc6e27b68ccaf84f6bf8c62e05bb62669a50473a5c699/static/images/quickstart/phone/buy-phone-number-twilio.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094510Z&X-Amz-Expires=604800&X-Amz-Signature=8121c2c97db670a820ad522b18b7f6fa34a09c620d533590e7aaae49ee7310d3&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Get your Twilio credentials

Open the Twilio Console Dashboard and locate **Account Info**. Copy the **Account SID**, then reveal and copy the **Auth Token**. See Twilio's guide to [finding your Auth Token](https://help.twilio.com/articles/223136027).

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/92740d06eb8e9094c3d993baa8c1f9f8ddd7ceb0566f07e1c266ebca61fca35d/static/images/quickstart/phone/twilio-api-key-nav.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094510Z&X-Amz-Expires=604800&X-Amz-Signature=4dd3b903ac8466341368dd18f5d0eccac1340534289bc05ffea796626e7701b2&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/588f17d4bdc8f4da84dbfd35bd8790fc875119bbedc26e725e82c0c633814ffa/static/images/quickstart/phone/twilio-credentials.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094510Z&X-Amz-Expires=604800&X-Amz-Signature=f57a46bd27c16895954699849b6666fc47404f609ae1825ed7b95e594f56dc98&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Open the phone number options

Open the [Dashboard](https://dashboard.vapi.ai), select **Phone Numbers**, and select **Create Phone Number**.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/3471b687aef52a6ffc705b124ca5b24a698d6abcc9ad4d6971598c26c95dd8e1/static/images/phone-numbers/free-telephony/phone-numbers-create-button-dashboard.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094510Z&X-Amz-Expires=604800&X-Amz-Signature=41d96d57e1a62292e47b72c22bb945ea00d3651e83ab84a130c4104a0c3a9a4b&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

Choose **Import Twilio** under **Phone Number Options**.

#### Enter the Twilio number and credentials

Enter the number, including its country code, in **Twilio Phone Number**. Enter your **Twilio Account SID** and **Twilio Auth Token**.

Optionally, enter a descriptive **Label** and choose whether **SMS Enabled** should be on. Then select **Import from Twilio**.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/d2500a435ba9e0886be2b6b26d96627d68afb6f463644def9fc290b94221256d/static/images/quickstart/phone/import-twilio-number-dashboard-current.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094510Z&X-Amz-Expires=604800&X-Amz-Signature=1c55766a0029679b87126961b1b432017ffdf2e389b4ab56bbc0822ce010f0de&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Use the imported number

Open the imported phone number. You can now assign it to an assistant for inbound calls or use it to place outbound calls.
