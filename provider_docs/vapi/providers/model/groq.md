<!-- source: https://docs.vapi.ai/providers/model/groq.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Groq

> Connect Groq to Vapi, choose a supported model, and configure it as your assistant's language model.

Groq provides low-latency inference for supported open and partner models. In Vapi, Groq acts as the language model that generates your assistant's responses.

You can use Groq through Vapi's default integration, or use your own Groq account by connecting it in [Integrations](/providers/integrations).

## Language model

Set `model.provider` to `groq` and `model.model` to one of the supported models below.

```bash
curl -X PATCH "https://api.vapi.ai/assistant/ASSISTANT_ID" \
  -H "Authorization: Bearer $VAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": { "provider": "groq", "model": "openai/gpt-oss-120b" }
  }'
```

For additional API configuration options, review the [`GroqModel` fields](/api-reference/assistants/create#request.body.model.GroqModel) in the Create Assistant API reference.

These are the Groq models currently selectable in Vapi.

| Model                          | Model ID                                    |
| ------------------------------ | ------------------------------------------- |
| GPT-OSS 20B                    | `openai/gpt-oss-20b`                        |
| GPT-OSS 120B                   | `openai/gpt-oss-120b`                       |
| Kimi K2 Instruct 0905          | `moonshotai/kimi-k2-instruct-0905`          |
| Llama 4 Scout 17B 16e Instruct | `meta-llama/llama-4-scout-17b-16e-instruct` |
| Compound Beta                  | `compound-beta`                             |
| Compound Beta Mini             | `compound-beta-mini`                        |

## Related

#### [Groq models](https://console.groq.com/docs/models)

Check current upstream availability and model lifecycle information.

#### [Language models](/providers/model/overview)

Compare every language model provider Vapi supports.
