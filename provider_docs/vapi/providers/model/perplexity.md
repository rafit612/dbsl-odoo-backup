<!-- source: https://docs.vapi.ai/providers/model/perplexity.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Perplexity

> Connect a Perplexity account to Vapi and configure an assistant with an exact model ID supported by the Perplexity Sonar API.

## What is Perplexity

Perplexity provides online language models that can generate responses using current web information. Use the Perplexity integration when you want a Sonar model to generate your Vapi assistant's responses.

## Connect Perplexity

Before using Perplexity, connect your account on the [Integrations](https://dashboard.vapi.ai/settings/integrations) page.

## Language model

Set `model.provider` to `perplexity-ai`. Set `model.model` to the exact model ID from the [Perplexity Sonar model catalog](https://docs.perplexity.ai/docs/sonar/models) that your connected account can access.

```bash
curl -X PATCH "https://api.vapi.ai/assistant/ASSISTANT_ID" \
  -H "Authorization: Bearer $VAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": {
      "provider": "perplexity-ai",
      "model": "YOUR_PERPLEXITY_MODEL_ID"
    }
  }'
```

For additional configuration options, review the [`PerplexityAIModel` fields](/api-reference/assistants/create#request.body.model.PerplexityAIModel) in the Create Assistant API reference.

## Related

#### [Perplexity Sonar models](https://docs.perplexity.ai/docs/sonar/models)

Browse the Sonar model IDs currently accepted by Perplexity.

#### [Language models](/providers/model/overview)

Compare every language model provider Vapi supports.
