<!-- source: https://docs.vapi.ai/providers/model/cerebras.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Cerebras

> Connect a Cerebras API key to Vapi and configure an assistant with a supported Cerebras model.

Cerebras is a large language model provider that runs open models with very fast inference. Connect your own Cerebras account to use its models on a Vapi assistant.

## What is Cerebras

Cerebras serves open large language models on its own inference hardware, optimized for low latency.

## Connect Cerebras

Cerebras requires your own account. Connect your Cerebras API key on the [Integrations](/providers/integrations) page before configuring an assistant. Without a connected Cerebras key, the models below will not work.

## Language model

Set `model.provider` to `cerebras` and `model.model` to a supported model.

```bash
curl -X PATCH "https://api.vapi.ai/assistant/ASSISTANT_ID" \
  -H "Authorization: Bearer $VAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": { "provider": "cerebras", "model": "llama3.1-8b" }
  }'
```

For additional API configuration options, review the [`CerebrasModel` fields](/api-reference/assistants/create#request.body.model.CerebrasModel) in the Create Assistant API reference.

| Model        | Model ID      |
| ------------ | ------------- |
| Llama 3.1 8B | `llama3.1-8b` |

## Related

#### [Integrations](/providers/integrations)

Connect your Cerebras API key.

#### [Language models](/providers/model/overview)

Compare every language model provider Vapi supports.
