<!-- source: https://docs.vapi.ai/providers/model/mistral.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Mistral

> Connect Mistral to Vapi to use Mistral Large and Mistral Small as your voice agent's language model. Configure it in the dashboard.

Mistral is a large language model provider whose models generate your voice agent's responses. This page covers what Mistral is and the models it supports.

## What is Mistral

Mistral builds a family of large language models. On Vapi, you select a Mistral model as the LLM for a voice agent from the dashboard.

You can use Mistral through Vapi's default integration, or use your own Mistral account by connecting it in [Integrations](/providers/integrations).

## Language model

In an assistant's model settings in the [Vapi Dashboard](https://dashboard.vapi.ai), select **Mistral** as the provider, then choose a model.

For additional API configuration options, see [Create Assistant](/api-reference/assistants/create) in the API reference.

| Model         | Model ID               |
| ------------- | ---------------------- |
| Mistral Large | `mistral-large-latest` |
| Mistral Small | `mistral-small-latest` |

## Related

#### [Model providers](/providers/model/overview)

Compare every LLM provider Vapi supports.
