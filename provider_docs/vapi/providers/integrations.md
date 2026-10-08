<!-- source: https://docs.vapi.ai/providers/integrations.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Integrations

> Integrations let you connect your own provider accounts to Vapi. Learn what an integration is, when you need one, and how to add provider credentials in the dashboard.

An integration connects your own provider account to Vapi, so a provider runs on your credentials instead of Vapi's. Use one when you want to run a provider on your own account, for example to use your own plan, rate limits, or custom models. This guide shows you how to add a provider's credentials to Vapi.

## How it works

By default, Vapi provides access to its supported providers, so you can select a voice, model, or transcriber on an assistant without any setup. You only add an integration when you want to use your own account with a provider.

When you add your own credentials for a provider, Vapi uses your account with that provider. If you don't add an integration, Vapi's default access is used.

## Prerequisites

* An account with the provider you want to connect.
* That provider's API key or credentials, with access to every endpoint Vapi calls for that provider.

> **Note**
>
> Some providers let you restrict API keys to specific endpoints, while others do not. When a provider supports endpoint restrictions, grant access to every endpoint Vapi uses. Check the provider's page under [Voices](/providers/voice/overview), [Models](/providers/model/overview), or [Transcribers](/providers/transcriber/overview) for provider-specific API key requirements.

## Steps

#### Open Integrations in the dashboard

In the [Vapi Dashboard](https://dashboard.vapi.ai), open **Integrations**.

#### Select the provider

Choose the provider you want to connect from the list.

#### Add your credentials

Enter your provider API key or credentials and save. Vapi validates them when you save.

#### Use the provider on an assistant

Select the provider on an assistant as usual. Vapi now uses your account for that provider.

## Verify it works

After you save, the dashboard shows the provider as connected. Select the provider on an assistant and start a call or chat to confirm it runs on your account.

## Related

#### [Model providers](/providers/model/overview)

The LLM providers you can use as an assistant's model.

#### [Voices](/providers/voice/overview)

The text-to-speech providers you can use for an assistant's voice.
