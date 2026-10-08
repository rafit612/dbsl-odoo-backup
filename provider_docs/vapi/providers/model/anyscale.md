<!-- source: https://docs.vapi.ai/providers/model/anyscale.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Anyscale

> Connect an Anyscale account to Vapi and configure an assistant with the exact model ID available through your Anyscale account.

## What is Anyscale

Anyscale provides OpenAI-compatible endpoints for serving language models. Use the Anyscale integration when you want your Vapi assistant to use a model available through your Anyscale account.

## Connect Anyscale

Before using Anyscale, connect your account on the [Integrations](https://dashboard.vapi.ai/settings/integrations) page.

## Language model

Set `model.provider` to `anyscale`. Set `model.model` to the exact model ID available through your connected Anyscale account.

```bash
curl -X PATCH "https://api.vapi.ai/assistant/ASSISTANT_ID" \
  -H "Authorization: Bearer $VAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": {
      "provider": "anyscale",
      "model": "YOUR_ANYSCALE_MODEL_ID"
    }
  }'
```

For additional configuration options, review the [`AnyscaleModel` fields](/api-reference/assistants/create#request.body.model.AnyscaleModel) in the Create Assistant API reference.

## Related

#### [Anyscale model serving](https://docs.anyscale.com/llm/serving)

Learn how Anyscale serves language models through OpenAI-compatible endpoints.

#### [Language models](/providers/model/overview)

Compare every language model provider Vapi supports.
