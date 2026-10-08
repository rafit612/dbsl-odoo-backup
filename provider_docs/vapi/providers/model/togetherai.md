<!-- source: https://docs.vapi.ai/providers/model/togetherai.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Together AI

> Connect a Together AI account to Vapi and configure an assistant with an exact model ID from Together AI's current serverless catalog.

## What is Together AI

Together AI provides hosted inference for language models. Use the Together AI integration when you want your Vapi assistant to use a model available through your Together AI account.

## Connect Together AI

Before using Together AI, connect your account on the [Integrations](https://dashboard.vapi.ai/settings/integrations) page.

## Language model

Set `model.provider` to `together-ai`. Set `model.model` to the exact model ID from the [Together AI serverless model catalog](https://docs.together.ai/docs/serverless/models) that your connected account can access.

```bash
curl -X PATCH "https://api.vapi.ai/assistant/ASSISTANT_ID" \
  -H "Authorization: Bearer $VAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": {
      "provider": "together-ai",
      "model": "YOUR_TOGETHER_AI_MODEL_ID"
    }
  }'
```

For additional configuration options, review the [`TogetherAIModel` fields](/api-reference/assistants/create#request.body.model.TogetherAIModel) in the Create Assistant API reference.

## Related

#### [Together AI models](https://docs.together.ai/docs/serverless/models)

Browse Together AI's current serverless model catalog.

#### [Language models](/providers/model/overview)

Compare every language model provider Vapi supports.
