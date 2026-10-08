<!-- source: https://docs.vapi.ai/phone-numbers/inbound-sms.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Inbound SMS

> Let Vapi agents auto-start a conversation from an incoming text message, supported for Twilio US numbers with SMS enabled on US-to-US messaging only.

## Overview

Vapi agents can automatically initiate a conversation when your number receives an inbound SMS.

> **Warning**
>
> Inbound SMS is currently supported only for **Twilio US numbers** with **SMS enabled**, and only for **US ↔ US** messaging. Messages sent from or to non‑US numbers are not supported.

When enabled, Vapi configures the Twilio Messaging webhook on your number so inbound texts start a session with your agent.

> **Tip**
>
> Prefer a walkthrough? Watch the video guide: [Inbound SMS with Vapi](https://www.youtube.com/watch?v=NCf9Q-z-xUk)

## Requirements

* **Twilio number in the US**
* **SMS capability enabled** on that number (in Twilio and in Vapi)
* **US-to-US** messaging only
* **Usage-based billing:** Usage-based subscriptions need a saved payment method and, if they are less than 30 days old, one completed payment. Without these, Vapi receives the inbound SMS message and creates a session but does not send a reply or show an error. See [Chat troubleshooting](/chat/quickstart#troubleshooting).

## Set up from the Dashboard

#### Open the Twilio import form

Open the [Dashboard](https://dashboard.vapi.ai), select **Phone Numbers**, and select **Create Phone Number**. Choose **Import Twilio** under **Phone Number Options**.

#### Import the number with SMS enabled

Enter the number and its Twilio credentials. Turn on **SMS Enabled**, then select **Import from Twilio**. Vapi will configure the Twilio Messaging webhook to route inbound texts to your agent.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/d2500a435ba9e0886be2b6b26d96627d68afb6f463644def9fc290b94221256d/static/images/quickstart/phone/import-twilio-number-dashboard-current.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095248Z&X-Amz-Expires=604800&X-Amz-Signature=f16caa8844c2da1bfd63ff3b2fe72dbb24fcb62ed993f5567230c4d77c5e960a&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

For the complete import workflow, see [Import a Twilio number](/phone-numbers/import-twilio).

#### Choose an assistant (optional)

To assign a default assistant, open the imported phone number. Under **Inbound Settings**, choose the **Assistant** that should handle conversations for this number, then select **Save**. Inbound texts will start a session with that assistant.

## Set up via API

You can enable inbound SMS while creating or updating a Twilio phone number by setting `smsEnabled: true`.

### Create or import a Twilio number with SMS enabled

### Request

POST [https://api.vapi.ai/phone-number](https://api.vapi.ai/phone-number)

```curl
curl -X POST https://api.vapi.ai/phone-number \
     -H "Authorization: Bearer <token>" \
     -H "Content-Type: application/json" \
     -d '{
  "provider": "byo-phone-number",
  "credentialId": "string"
}'
```

```python
from vapi import Vapi
from vapi.phone_numbers import CreatePhoneNumbersRequest_ByoPhoneNumber

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.phone_numbers.create(
    request=CreatePhoneNumbersRequest_ByoPhoneNumber(
        credential_id="string",
    ),
)

```

```go
package example

import (
    context "context"

    serversdkgo "github.com/VapiAI/server-sdk-go"
    client "github.com/VapiAI/server-sdk-go/client"
    option "github.com/VapiAI/server-sdk-go/option"
)

func do() {
    client := client.NewClient(
        option.WithToken(
            "YOUR_TOKEN_HERE",
        ),
    )
    request := &serversdkgo.CreatePhoneNumbersRequest{
        ByoPhoneNumber: &serversdkgo.CreateByoPhoneNumberDto{
            CredentialId: "string",
        },
    }
    client.PhoneNumbers.Create(
        context.TODO(),
        request,
    )
}

```

Key fields:

* **provider**: `twilio`
* **smsEnabled**: `true` (lets Vapi manage Twilio Messaging webhooks)

**`smsEnabled`** `boolean` — default: true

Controls whether Vapi configures the Twilio Messaging webhook during import/creation. If `false`, Vapi leaves your Twilio messaging URL unchanged.

---

### Enable SMS on an existing number

### Request

PATCH [https://api.vapi.ai/phone-number/\{id}](https://api.vapi.ai/phone-number/\{id})

```curl
curl -X PATCH https://api.vapi.ai/phone-number/id \
     -H "Authorization: Bearer <token>" \
     -H "Content-Type: application/json" \
     -d '{}'
```

```python
from vapi import Vapi

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.phone_numbers.update(
    id="id",
)

```

```go
package example

import (
    context "context"

    serversdkgo "github.com/VapiAI/server-sdk-go"
    client "github.com/VapiAI/server-sdk-go/client"
    option "github.com/VapiAI/server-sdk-go/option"
)

func do() {
    client := client.NewClient(
        option.WithToken(
            "YOUR_TOKEN_HERE",
        ),
    )
    request := &serversdkgo.UpdatePhoneNumbersRequest{
        Id: "id",
    }
    client.PhoneNumbers.Update(
        context.TODO(),
        request,
    )
}

```

Update your number to set `smsEnabled: true` if it was previously disabled.

## Notes and limitations

* **US-only**: Both sender and recipient must be US numbers.
* **Twilio only**: Other telephony providers are not supported for inbound SMS at this time.
* **Webhooks**: With `smsEnabled: true`, Vapi manages the Twilio Messaging webhook for you.

For full endpoint details, see the [OpenAPI reference](https://api.vapi.ai/api-json).

## Next steps

Now that you have inbound SMS enabled:

* **[SMS chat](/chat/sms-chat)** - Learn how customers can have full conversations with your assistants via SMS
* **[Session management](/chat/session-management)** - Understand how SMS conversations maintain context automatically
* **[Chat quickstart](/chat/quickstart)** - Explore the underlying chat technology powering SMS interactions
