<!-- source: https://docs.vapi.ai/chat/quickstart.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Chat quickstart

> Create a text chat with a Vapi assistant, send messages through the Chat API, continue conversations, pass variables, and integrate with TypeScript apps.

## Overview

Build a customer service chat bot that can handle text-based conversations through your application. Perfect for adding AI chat to websites, mobile apps, or messaging platforms.

**What You'll Build:**

* A working chat integration that responds to user messages
* Context-aware conversations that remember previous messages
* Both one-shot and multi-turn conversation patterns

**Agent Capabilities:**

* Instant text responses without voice processing
* Maintains conversation context across multiple messages
* Compatible with existing OpenAI workflows

## Prerequisites

* A [Vapi account](https://dashboard.vapi.ai/)
* An existing assistant or willingness to create one
* Basic knowledge of making API requests
* For a usage-based subscription, the billing setup described in [Troubleshooting](#troubleshooting)

## Scenario

We'll create a customer support chat for "TechFlow", a software company that wants to handle common questions via text chat before escalating to human agents.

---

## 1. Get Your API Credentials

#### Get your Vapi private API key

Follow the [Vapi API key guide](/security-and-privacy/api-keys) to create, view, or copy a private key. Use this key to authenticate server-side chat requests.

> **Warning**
>
> Keep this key secure - never expose it in client-side code.

---

## 2. Create or Select an Assistant

#### Navigate to Assistants

In your Vapi dashboard, click `Assistants` in the left sidebar.

#### Create a new assistant (or use existing)

* Click `Create Assistant` if you need a new one
* Select `Blank Template` as your starting point
* Name it `TechFlow Support`
* Set the first message to: `Hello! I'm here to help with TechFlow questions. What can I assist you with today?`

#### Configure the system prompt

Update the system prompt to:

**`System Prompt`**

```txt title="System Prompt" maxLines=8
You are a helpful customer support agent for TechFlow, a software company. 

Your role:
- Answer common questions about our products
- Help troubleshoot basic issues  
- Escalate complex problems to human agents

Keep responses concise and helpful. Always maintain a friendly, professional tone.
```

#### Copy the Assistant ID

After publishing, copy the Assistant ID from the URL or assistant details. You'll need this for API calls.

---

## 3. Send Your First Chat Message

#### Test with curl

Replace `YOUR_API_KEY` and `your-assistant-id` with your actual values:

**`First Chat Request`**

```bash title="First Chat Request"
curl -X POST https://api.vapi.ai/chat \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "assistantId": "your-assistant-id",
    "input": "Hi, I need help with my TechFlow account"
  }'
```

#### Verify the response

You should receive a JSON response like:

**`Chat Response`**

```json title="Chat Response"
{
  "id": "chat_abc123",
  "assistantId": "your-assistant-id",
  "messages": [
    {
      "role": "user",
      "content": "Hi, I need help with my TechFlow account"
    }
  ],
  "output": [
    {
      "role": "assistant",
      "content": "I'd be happy to help with your TechFlow account! What specific issue are you experiencing?"
    }
  ],
  "createdAt": "2024-01-15T09:30:00Z",
  "updatedAt": "2024-01-15T09:30:00Z"
}
```

---

## 4. Build a Multi-Turn Conversation

#### Continue the conversation

Use the `previousChatId` from the first response to maintain context:

**`Follow-up Message`**

```bash title="Follow-up Message"
curl -X POST https://api.vapi.ai/chat \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "assistantId": "your-assistant-id",
    "previousChatId": "chat_abc123",
    "input": "I forgot my password and can't log in"
  }'
```

#### Test context awareness

Send another message to verify the assistant remembers the conversation:

**`Context Test`**

```bash title="Context Test"
curl -X POST https://api.vapi.ai/chat \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "assistantId": "your-assistant-id", 
    "previousChatId": "chat_abc123",
    "input": "What was my original question?"
  }'
```

---

## 5. Pass Dynamic Variables

#### Configure variables in your assistant

In your assistant's system prompt, you can reference dynamic variables using `{{variableName}}` syntax:

**`System Prompt with Variables`**

```txt title="System Prompt with Variables"
You are a helpful customer support agent for {{companyName}}.

Your role:
- Answer questions about {{companyName}}'s products
- Help customers with their {{serviceType}} needs
- Escalate to human agents when needed

Current customer tier: {{customerTier}}
```

#### Pass variables in your chat request

Use `assistantOverrides.variableValues` to pass dynamic data:

**`Chat Request with Variables`**

```bash title="Chat Request with Variables"
curl -X POST https://api.vapi.ai/chat \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "assistantId": "your-assistant-id",
    "input": "I need help with my account",
    "assistantOverrides": {
      "variableValues": {
        "companyName": "TechFlow Solutions",
        "serviceType": "software",
        "customerTier": "Premium"
      }
    }
  }'
```

---

## 6. Integrate with TypeScript

#### Create a simple chat function

Here's a TypeScript function you can use in your application:

**`chat.ts`**

```typescript title="chat.ts"
interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
}

interface ChatApiResponse {
  id: string;
  assistantId: string;
  messages: ChatMessage[];
  output: ChatMessage[];
  createdAt: string;
  updatedAt: string;
  orgId?: string;
  sessionId?: string;
  name?: string;
}

interface ChatResponse {
  chatId: string;
  response: string;
  fullData: ChatApiResponse;
}

async function sendChatMessage(
  message: string, 
  previousChatId?: string
): Promise<ChatResponse> {
  const response = await fetch('https://api.vapi.ai/chat', {
    method: 'POST',
    headers: {
      'Authorization': 'Bearer YOUR_API_KEY',
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({
      assistantId: 'your-assistant-id',
      input: message,
      ...(previousChatId && { previousChatId })
    })
  });

  if (!response.ok) {
    throw new Error(`HTTP error! status: ${response.status}`);
  }

  const chat: ChatApiResponse = await response.json();
  return {
    chatId: chat.id,
    response: chat.output[0].content,
    fullData: chat
  };
}

// Usage example
const firstMessage = await sendChatMessage("Hello, I need help");
console.log(firstMessage.response);

const followUp = await sendChatMessage("Tell me more", firstMessage.chatId);
console.log(followUp.response);
```

#### Test your integration

Run your TypeScript code to verify the chat integration works correctly.

---

## 7. Test Your Chat Bot

#### Test various scenarios

Try these test cases to ensure your chat bot works correctly:

**`Test Case 1: General Question`**

```bash title="Test Case 1: General Question"
curl -X POST https://api.vapi.ai/chat \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "assistantId": "your-assistant-id",
    "input": "What are your business hours?"
  }'
```

**`Test Case 2: Technical Issue`**

```bash title="Test Case 2: Technical Issue"
curl -X POST https://api.vapi.ai/chat \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "assistantId": "your-assistant-id",
    "input": "My app keeps crashing when I try to export data"
  }'
```

#### Verify conversation memory

Send follow-up messages using `previousChatId` to ensure context is maintained.

## Troubleshooting

The Chat API returns HTTP `402` when a usage-based subscription does not meet a billing requirement. Use the message to identify the required action.

| Message                                                                             | What it means                                                                       | What to do                                                                                                                  |
| ----------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| `Add a payment method to use chat. Pay-as-you-go orgs require a card on file.`      | The subscription does not have a saved payment method.                              | [Add a payment method](/billing/manage-billing-and-credits).                                                                |
| `Purchase credits to use chat. New pay-as-you-go orgs require a completed payment.` | The usage-based subscription is less than 30 days old and has no completed payment. | [Buy credits](/billing/manage-billing-and-credits) or complete another purchase. Adding a card does not count as a payment. |

## Frequently asked questions

#### What billing setup is required to use chat?

Every usage-based subscription needs a saved payment method. During its first 30 days, it must also have completed a payment. Enterprise plans do not have these requirements.

#### Does this requirement affect voice calls?

No. The purchase requirement applies only to chat.

#### Does adding a card count as a completed purchase?

No. Adding a card authorizes future charges but does not complete a payment. To unblock chat during the first 30 days, [buy credits](/billing/manage-billing-and-credits) or complete another purchase.

#### Does the completed payment expire?

No. One completed payment permanently satisfies the requirement for the subscription. The payment does not need to be recent or recurring.

#### What happens after the first 30 days?

The completed-payment requirement ends when the usage-based subscription reaches 30 days old. The subscription still needs a saved payment method to use chat.

#### How quickly does access return after payment?

Chat access usually returns within one minute after the payment settles. If chat remains blocked, wait one minute, refresh the Dashboard, and try again.

## Limitations

> **Note**
>
> **Current chat functionality limitations:**
>
> * Server webhook events (status updates, end-of-call reports, etc.) are not supported

## Webhook Support

> **Note**
>
> The chat API supports the following webhook events through server messaging:
>
> * **`chat.created`** - Triggered when a new chat conversation is initiated
> * **`chat.deleted`** - Triggered when a chat conversation is deleted
>
> To receive these webhooks, go to your Assistant page in the Dashboard and navigate to "Server Messaging" and select the events you want to receive.
>
> These webhooks are useful for tracking conversation analytics, maintaining conversation history in your own database, and triggering follow-up actions.

## Next Steps

Take your chat bot to the next level:

* **[Streaming responses](/chat/streaming)** - Add real-time typing indicators and progressive responses
* **[Non-streaming responses](/chat/non-streaming)** - Learn about sessions and complex conversation flows
* **[Session management](/chat/session-management)** - Learn advanced context management with sessions and previousChatId
* **[Chat logs](/observability/logs/chat-logs)** - Review chat inputs, outputs, message history, and costs
* **[OpenAI compatibility](/chat/openai-compatibility)** - Integrate with existing OpenAI workflows

> **Note**
>
> Need help? Ask other developers in the [Vapi Discord community](https://discord.gg/v5Ee6FhAZt) or mention us on [X/Twitter](https://x.com/Vapi_AI).
