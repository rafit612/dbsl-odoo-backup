<!-- source: https://docs.vapi.ai/tools/transfer-call/warm-transfer.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Configure warm transfer modes

> Configure traditional warm transfer modes in the Vapi Dashboard or API, including messages, summaries, operator-first timing, TwiML, and timeouts.

Traditional warm transfer dials the destination, delivers context on the destination call leg, and then connects the customer. Use these modes when the destination needs a fixed message, generated summary, or [Twilio Markup Language (TwiML)](https://www.twilio.com/docs/voice/twiml) instructions before receiving the call.

This guide starts with an existing transfer call tool. To create the tool, configure destinations, and add it to an assistant, follow [Transfer Call tool](/tools/transfer-call). For an AI conversation with the destination, use [Assistant-based warm transfer](/calls/assistant-based-warm-transfer).

> **Warning**
>
> These five warm-transfer modes are supported on Twilio calls. Vapi uses Twilio while dialing and controlling the separate call to the receiving person, called the destination leg. Test the transfer through the same Twilio phone number and destination you will use in production.

## Choose a warm transfer mode

Choose the mode based on what the destination should hear and whether Vapi should wait for the destination to speak.

| Dashboard mode                                          | API value                                                             | Destination experience                                       |
| ------------------------------------------------------- | --------------------------------------------------------------------- | ------------------------------------------------------------ |
| **Warm Transfer with Message**                          | `warm-transfer-say-message`                                           | Hears a fixed message before connection                      |
| **Warm Transfer with Summary**                          | `warm-transfer-say-summary`                                           | Hears a generated conversation summary before connection     |
| **Warm Transfer with TwiML**                            | `warm-transfer-twiml`                                                 | Receives the configured TwiML instructions before connection |
| **Warm Transfer - Wait for Operator, Then Say Message** | `warm-transfer-wait-for-operator-to-speak-first-and-then-say-message` | Speaks first, then hears a fixed message                     |
| **Warm Transfer - Wait for Operator, Then Say Summary** | `warm-transfer-wait-for-operator-to-speak-first-and-then-say-summary` | Speaks first, then hears a generated summary                 |

The wait-first modes are useful when the destination has an automated greeting or when you want to avoid speaking over the operator. Their `timeout` controls how long Vapi waits before delivering the message or summary.

For more information about **Warm Transfer - Experimental**, including how to configure an AI assistant to speak with the destination before connecting the customer, see [Assistant-based warm transfer](/calls/assistant-based-warm-transfer).

## Configure warm transfer

Update the transfer plan on each destination that should use a traditional warm transfer.

#### Dashboard

#### Open the transfer destination

In the Vapi Dashboard, open **Tools**, select the transfer call tool, and expand **Destinations**. Select the phone-number destination you want to configure.

#### Select the transfer mode

Expand **Transfer Plan**. Under **Transfer Mode**, select one of the five warm-transfer modes covered by this guide.

![Transfer Mode menu showing five traditional warm-transfer modes and assistant-based warm transfer](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/190a0e0ec1e8fba575efd06b8f9c46f4a2b9e9a7477e7009ca56ee21bf3ffeca/static/images/tools/transfer-call/transfer-mode-menu.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095240Z&X-Amz-Expires=604800&X-Amz-Signature=b165d304886ca508f78dc81bde39115f0683cabde2fd8fcfa87b0514e54f1127&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Configure the destination content

For a message mode, enter the fixed introduction under **Message to Operator**.

For a summary mode, use **Summary Plan** to enable summary generation. Configure the system message, the user message containing `{{transcript}}`, and a summary timeout from 1 to 60 seconds.

For the TwiML mode, enter valid TwiML in **TwiML**.

#### Configure wait-first timing

For either wait-first mode, set **Wait for Operator Timeout (seconds)** from 1 to 600 seconds. The default is 60 seconds.

#### Save the tool

Click **Save**, then place a test call using the same telephony provider and destination type you will use in production.

#### curl

#### Update the destination

Replace `YOUR_API_KEY`, `TOOL_ID`, and the destination phone number. This example configures **Warm Transfer with Message** through the [Update Tool endpoint](/api-reference/tools/update).

```bash
curl --request PATCH \
  --url https://api.vapi.ai/tool/TOOL_ID \
  --header 'Authorization: Bearer YOUR_API_KEY' \
  --header 'Content-Type: application/json' \
  --data '{
    "destinations": [
      {
        "type": "number",
        "number": "+14155550100",
        "description": "Transfer to an account specialist after the customer agrees",
        "transferPlan": {
          "mode": "warm-transfer-say-message",
          "message": "A customer needs help with an account issue. Connecting the caller now."
        }
      }
    ]
  }'
```

The `destinations` array replaces the tool's current destinations. Include every destination that should remain on the tool.

#### Choose another warm-transfer plan

Keep the destination configuration and replace only `transferPlan` with one of the following examples.

#### Wait for the operator, then say a message

```json
{
  "mode": "warm-transfer-wait-for-operator-to-speak-first-and-then-say-message",
  "message": "A customer needs help with an account issue. Connecting the caller now.",
  "timeout": 60
}
```

#### Generate and say a summary

```json
{
  "mode": "warm-transfer-say-summary",
  "summaryPlan": {
    "enabled": true,
    "timeoutSeconds": 5,
    "messages": [
      {
        "role": "system",
        "content": "Summarize why the caller needs help in two sentences. Return only the summary."
      },
      {
        "role": "user",
        "content": "{{transcript}}"
      }
    ]
  }
}
```

#### Wait for the operator, then say a summary

```json
{
  "mode": "warm-transfer-wait-for-operator-to-speak-first-and-then-say-summary",
  "timeout": 60,
  "summaryPlan": {
    "enabled": true,
    "timeoutSeconds": 5,
    "messages": [
      {
        "role": "system",
        "content": "Summarize why the caller needs help in two sentences. Return only the summary."
      },
      {
        "role": "user",
        "content": "{{transcript}}"
      }
    ]
  }
}
```

#### Execute TwiML

```json
{
  "mode": "warm-transfer-twiml",
  "twiml": "<Say>Hello, a customer needs help with billing.</Say><Pause length=\"1\"/><Say>Connecting the caller now.</Say>"
}
```

## Configure messages and summaries

A message mode speaks the exact value of `transferPlan.message`. Use it when every call to the destination can use the same introduction.

A summary mode generates destination-specific context with `transferPlan.summaryPlan`. The user message must include `{{transcript}}` if the summary should use the conversation. This is separate from the assistant's end-of-call analysis summary, which runs after the call and is not spoken during transfer.

Keep destination introductions short. The destination is waiting to receive a live caller, so include only the caller's intent and the information needed to accept the call. A `message` value can be at most 1,000 characters.

## Configure TwiML

Use `warm-transfer-twiml` when the destination call leg needs instructions beyond a single message. See Twilio's [TwiML for Programmable Voice reference](https://www.twilio.com/docs/voice/twiml) for the XML format and general behavior. The `twiml` value can contain at most 4,096 characters and supports these verbs in a Vapi transfer:

* `Say`
* `Play`
* `Gather`
* `Pause`
* `Hangup`

The TwiML runs on the destination call leg before the customer is connected. Test menus and `Gather` behavior with the exact destination system used in production.

![Vapi Dashboard showing Warm Transfer with TwiML and an example TwiML message](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/c4147817b1b27c168121e73c4dd9e3ab98603b21c9184d5b3eaee87d9e9f4ee4/static/images/tools/transfer-call/warm-transfer-twiml-dashboard.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095240Z&X-Amz-Expires=604800&X-Amz-Signature=82e65ec470b6274b82231b20a2178fcb805ddffc7495bede2dbda299aacbbfe7&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

## Verify the warm transfer

Place a test call and trigger the configured destination. Confirm that:

1. The destination rings before the customer is connected.
2. The destination hears the configured message, generated summary, or TwiML output.
3. A wait-first mode allows the operator to speak before delivering the content.
4. The customer and destination can hear each other after the introduction.

In [**Logs → Calls**](/observability/logs/call-logs), inspect the transfer history and destination content. Check the **Logs** tab for validation, summary-generation, and transfer errors.

## Troubleshooting

| Symptom                                                       | Likely cause                                                                                              | Resolution                                                                                                                               |
| ------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| The call transfers, but the destination hears no introduction | The call is not using supported Twilio telephony or the selected mode does not match the configured field | Confirm the call's telephony provider. Use a message mode with `message`, a summary mode with `summaryPlan`, or TwiML mode with `twiml`. |
| The destination hears no summary                              | Only the assistant's end-of-call summary is configured                                                    | Enable `transferPlan.summaryPlan` on the destination and include `{{transcript}}` in its user message.                                   |
| Summary generation times out                                  | `summaryPlan.timeoutSeconds` is too short for the selected model                                          | Increase the timeout within the 1–60 second range and keep the summary prompt concise.                                                   |
| A wait-first transfer pauses too long                         | The operator or automated system did not produce detectable speech                                        | Reduce `transferPlan.timeout` or use the corresponding non-wait mode.                                                                    |
| The message talks over the destination greeting               | A non-wait mode starts the introduction immediately                                                       | Use the corresponding **Wait for Operator** mode and set an appropriate timeout.                                                         |
| The API rejects the TwiML                                     | The value is invalid XML, too long, or uses unsupported verbs                                             | Use valid XML under 4,096 characters and limit the instructions to the supported verbs.                                                  |
| The TwiML behaves differently from the test                   | The destination interactive voice response system handles timing or input differently                     | Test the same TwiML against the production destination and simplify `Gather`, `Pause`, or audio timing.                                  |

If the transfer is initiated but the destination never rings or the call drops, follow [Troubleshoot call forwarding drops](/phone-calling/in-call-control/transfer-calls/debug-forwarding-drops).

## API reference

The [Update Tool API reference](/api-reference/tools/update) documents transfer-plan messages, summary plans, timeouts, and TwiML fields.

## Related guides

#### [Transfer Call tool](/tools/transfer-call)

Create a transfer call tool and configure shared behavior.

#### [Blind transfer](/tools/transfer-call/blind-transfer)

Connect the caller immediately or add a SIP summary header.

#### [Assistant-based warm transfer](/calls/assistant-based-warm-transfer)

Let a transfer assistant converse with the destination.

#### [Troubleshoot forwarding drops](/phone-calling/in-call-control/transfer-calls/debug-forwarding-drops)

Diagnose incomplete transfers and provider routing failures.
