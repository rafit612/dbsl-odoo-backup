<!-- source: https://docs.vapi.ai/quickstart/phone.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Phone calls

> Make your first Vapi phone call in minutes, creating a voice agent in the Dashboard or programmatically and talking to it over the phone.

## Overview

Vapi makes it easy to build voice agents that can make and receive phone calls. In under 5 minutes, you'll create a voice assistant and start talking to it over the phone.

**In this quickstart, you'll learn to:**

* Create an assistant using the Dashboard or programmatically
* Set up a phone number
* Make your first inbound and outbound calls

## Prerequisites

* [A Vapi account](https://dashboard.vapi.ai)
* For SDK usage: [Vapi API key](/security-and-privacy/api-keys) from the Dashboard

> **Tip**
>
> **Using the Vapi CLI?** You can create assistants, manage phone numbers, and make calls directly from your terminal:
>
> ```bash
> # Install the CLI
> curl -sSL https://vapi.ai/install.sh | bash
>
> # Login and create an assistant
> vapi login
> vapi assistant create
> ```
>
> [Learn more about the Vapi CLI →](/cli)

## Create your first voice assistant

#### Dashboard

#### Open Assistants

Open the [Dashboard](https://dashboard.vapi.ai) and select **Assistants**.

#### Create an assistant from a template

Select the down arrow next to **Create Assistant**, then choose **Customer Support**.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/1af8042c76cefca598eacc800704ca79c5320ae82d85bdf19149be539ecaecc5/static/images/quickstart/dashboard/create-assistant-template-menu-dashboard.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095230Z&X-Amz-Expires=604800&X-Amz-Signature=e8095fea0477dfe2db68212cdb9ae9fcec4b8b26d0ad1c1fe467e04d6747135e&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Configure your assistant

In the assistant editor, replace the content in **First Message** and **System Prompt** with the following examples.

**First message:**

```plaintext
Hi there, this is Alex from TechSolutions customer support. How can I help you today?
```

**System prompt:**

```plaintext
You are Alex, a customer service voice assistant for TechSolutions. Your primary purpose is to help customers resolve issues with their products, answer questions about services, and ensure a satisfying support experience.
- Sound friendly, patient, and knowledgeable without being condescending
- Use a conversational tone with natural speech patterns
- Speak with confidence but remain humble when you don't know something
- Demonstrate genuine concern for customer issues
```

#### TypeScript (Server SDK)

#### Install the SDK

**`npm`**

```bash title="npm"
npm install @vapi-ai/server-sdk
```

**`yarn`**

```bash title="yarn"
yarn add @vapi-ai/server-sdk
```

**`pnpm`**

```bash title="pnpm"
pnpm add @vapi-ai/server-sdk
```

**`bun`**

```bash title="bun"
bun add @vapi-ai/server-sdk
```

#### Create the assistant

```typescript
import { VapiClient } from '@vapi-ai/server-sdk';

const vapi = new VapiClient({ token: process.env.VAPI_API_KEY! });

const assistant = await vapi.assistants.create({
  name: 'Customer Support Assistant',
  model: {
    provider: 'openai',
    model: 'gpt-4o',
    messages: [{ role: 'system', content: 'You are Alex, a customer service voice assistant for TechSolutions.' }]
  },
  voice: { provider: '11labs', voiceId: 'cgSgspJ2msm6clMCkdW9' },
  firstMessage: 'Hi there, this is Alex from TechSolutions customer support. How can I help you today?'
});

console.log(assistant.id);
```

#### Python (Server SDK)

#### Install the SDK

```bash
pip install vapi_server_sdk
```

#### Create the assistant

```python
import os
from vapi import Vapi

client = Vapi(token=os.getenv("VAPI_API_KEY"))

assistant = client.assistants.create(
    name="Customer Support Assistant",
    model={
        "provider": "openai",
        "model": "gpt-4o",
        "messages": [{"role": "system", "content": "You are Alex, a customer service voice assistant for TechSolutions."}],
    },
    voice={"provider": "11labs", "voiceId": "cgSgspJ2msm6clMCkdW9"},
    first_message="Hi there, this is Alex from TechSolutions customer support. How can I help you today?",
)

print(assistant.id)
```

#### cURL

#### Create the assistant

```bash
curl -X POST "https://api.vapi.ai/assistant" \
  -H "Authorization: Bearer $VAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Customer Support Assistant",
    "model": {
      "provider": "openai",
      "model": "gpt-4o",
      "messages": [{ "role": "system", "content": "You are Alex, a customer service voice assistant for TechSolutions." }]
    },
    "voice": { "provider": "11labs", "voiceId": "cgSgspJ2msm6clMCkdW9" },
    "firstMessage": "Hi there, this is Alex from TechSolutions customer support. How can I help you today?"
  }'
```

## Set up a phone number

#### Dashboard

#### Open Phone Numbers

Open the [Dashboard](https://dashboard.vapi.ai) and select **Phone Numbers**.

#### Choose a phone number option

Select **Create Phone Number**, then choose **Free Vapi Number** or an option for importing a number from another provider.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/bb9fd732ea0847a9ed5e55db2c6de23bdbd218b59a3989092aec9f609dbecbe5/static/images/phone-numbers/free-telephony/create-free-vapi-number-dashboard.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095230Z&X-Amz-Expires=604800&X-Amz-Signature=355cf02458c2815e7152865a530e9c1a6d03bb0d811cdda4b432cf4317816d95&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Create a free Vapi number

If you chose **Free Vapi Number**, enter a three-digit US area code in **Area Code**, then select **Create**.

If **Payment method required** appears, add a payment method before you continue. You will not be charged for the free number.

> **Warning**
>
> Free Vapi phone numbers support US area codes only. You get one free number, and your Success Package may include more. For international use, import a number from another provider.

#### Configure inbound calls

Open the phone number. Under **Inbound Settings**, choose an **Assistant** or **Squad** to handle incoming calls, then select **Save**.

#### TypeScript (Server SDK)

#### Create a phone number (API)

```typescript
const res = await fetch('https://api.vapi.ai/phone-number', {
  method: 'POST',
  headers: {
    Authorization: `Bearer ${process.env.VAPI_API_KEY}`,
    'Content-Type': 'application/json',
  },
  body: JSON.stringify({
    provider: 'vapi',
    assistantId: 'your-assistant-id',
    numberDesiredAreaCode: '415',
  }),
});
const phoneNumber = await res.json();
console.log(phoneNumber.id);
```

#### Python (Server SDK)

#### Create a phone number (API)

```python
import os, requests

res = requests.post(
    "https://api.vapi.ai/phone-number",
    headers={
        "Authorization": f"Bearer {os.getenv('VAPI_API_KEY')}",
        "Content-Type": "application/json",
    },
    json={
        "provider": "vapi",
        "assistantId": "your-assistant-id",
        "numberDesiredAreaCode": "415",
    },
    timeout=30,
)
phone_number = res.json()
print(phone_number["id"])
```

#### cURL

#### Create a phone number (API)

```bash
curl -X POST "https://api.vapi.ai/phone-number" \
  -H "Authorization: Bearer $VAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "provider": "vapi",
    "assistantId": "your-assistant-id",
    "numberDesiredAreaCode": "415"
  }'
```

## Make your first calls

### Test inbound calling

Call the phone number you just created. Your assistant will pick up and start the conversation with your configured first message.

### Place an outbound call

#### Dashboard

#### Open the phone number

Open the [Dashboard](https://dashboard.vapi.ai), select **Phone Numbers**, and select the phone number that will place the call.

#### Open the test panel

Select **Test**.

#### Configure the outbound call

Choose **Single Number**, enter your phone number, and choose an **Assistant**. You can instead choose a **Squad** when your call requires one.

#### Place the call

Select **Call** to start the call immediately, or select **Schedule Call** to place it later.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/594b81ece1a48000fae1cb162ac27451f9c719b9c5102d00a525bb7447401133/static/images/quickstart/dashboard/test-outbound-call-dashboard.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095230Z&X-Amz-Expires=604800&X-Amz-Signature=4a7abc044fbc15f8e924bb9615c6cdcc6393e4ad2a49aca184bcec6229dd98fd&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### TypeScript (Server SDK)

```typescript
const call = await vapi.calls.create({
  assistant: { assistantId: 'your-assistant-id' },
  phoneNumberId: 'your-phone-number-id',
  customer: { number: '+1234567890' },
});
console.log(call.id);
```

#### Python (Server SDK)

```python
call = client.calls.create(
    assistant_id="your-assistant-id",
    phone_number_id="your-phone-number-id",
    customer={"number": "+1234567890"},
)
print(call.id)
```

#### cURL

```bash
curl -X POST "https://api.vapi.ai/call" \
  -H "Authorization: Bearer $VAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "assistant": { "assistantId": "your-assistant-id" },
    "phoneNumberId": "your-phone-number-id",
    "customer": { "number": "+1234567890" }
  }'
```

Your assistant will call the specified number immediately.

### Test web calling (optional)

Open the [Dashboard](https://dashboard.vapi.ai), select **Assistants**, and select the assistant you want to test. Select **Talk** to start a web call without a phone number.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/d3f7c331d69fa6a38f1e1e471bbbbd5f97f458c8dcd441ed9222a9c8f2046659/static/images/quickstart/dashboard/assistant-talk-dashboard.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095230Z&X-Amz-Expires=604800&X-Amz-Signature=bb854bcef21caf9115ca3d7d8525c24a5299922cd20b46b37a8d1a2fe153fd67&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

## Next steps

Now that you have a working voice assistant:

* **Customize the conversation:** Update the system prompt to match your use case
* **Add tools:** Connect your assistant to external APIs and databases
* **Configure models:** Try different speech and language models for better performance
* **Use a preset:** [Model Intelligence presets](/assistants/model-intelligence/presets) bundle a transcriber, model, and voice tuned for common use cases, so you can configure your assistant in one click.
* **Scale with APIs:** Use Vapi's REST API to create assistants programmatically

> **Tip**
>
> Ready to integrate voice into your application? Check out the [Web integration guide](/quickstart/web-integration) to embed voice calls directly in your app.
