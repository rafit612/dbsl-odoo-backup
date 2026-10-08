<!-- source: https://docs.vapi.ai/providers/model/deepinfra.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# DeepInfra

> Connect a DeepInfra account to Vapi and configure an assistant with an exact model ID from DeepInfra's current model catalog.

## What is DeepInfra

DeepInfra provides hosted inference for language models. Use the DeepInfra integration when you want your Vapi assistant to use a model available through your DeepInfra account.

## Connect DeepInfra

Before using DeepInfra, connect your account on the [Integrations](https://dashboard.vapi.ai/settings/integrations) page.

## Language model

Set `model.provider` to `deepinfra`. Set `model.model` to the exact model ID from the [DeepInfra model catalog](https://docs.deepinfra.com/api-reference/models/models-list) that your connected account can access.

```bash
curl -X PATCH "https://api.vapi.ai/assistant/ASSISTANT_ID" \
  -H "Authorization: Bearer $VAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": {
      "provider": "deepinfra",
      "model": "YOUR_DEEPINFRA_MODEL_ID"
    }
  }'
```

For additional configuration options, review the [`DeepInfraModel` fields](/api-reference/assistants/create#request.body.model.DeepInfraModel) in the Create Assistant API reference.

## Related

#### [DeepInfra models](https://docs.deepinfra.com/api-reference/models/models-list)

Browse the models currently served by DeepInfra.

#### [Language models](/providers/model/overview)

Compare every language model provider Vapi supports.
