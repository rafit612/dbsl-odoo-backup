<!-- source: https://docs.vapi.ai/customization/custom-voices/elevenlabs.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# ElevenLabs

> Set up a custom or cloned ElevenLabs voice in Vapi, subscribing to an ElevenLabs API plan and adding your API key and voice ID to your assistant.

This guide outlines the procedure for integrating your cloned voice with ElevenLabs through the Vapi platform.

> **Note**
>
> An API subscription is required for this process to work.

#### Obtain an ElevenLabs API subscription

Visit the [ElevenLabs pricing page](https://elevenlabs.io/pricing) and subscribe to an API plan that suits your needs.

#### Retrieve your API key

Go to the 'Profile + Keys' section on the ElevenLabs website to get your API key.

> **Warning**
>
> Create an API key without endpoint access restrictions. ElevenLabs lets you [limit which endpoints a key can access](https://elevenlabs.io/docs/api-reference/authentication). Vapi needs access to the text-to-speech endpoints to generate speech and the voices endpoints to list, search, and sync voices. Restricted access can prevent voices from appearing in search or syncing to the voice library. To limit spending in ElevenLabs, set an ElevenLabs credit quota on the API key instead of restricting endpoint access.

#### Enter your API key in Vapi

Navigate to the [Vapi Integrations section](https://dashboard.vapi.ai/settings/integrations) and input your ElevenLabs API key under the ElevenLabs section.

Once you click save, your voice library will sync automatically.

#### Search and use your cloned voice

After syncing, you can search for your cloned voice in the "voices" tab in the assistants page, use it with your assistant.

## Troubleshooting

#### Your cloned voice does not appear when you search for it

Vapi uses your ElevenLabs API key to search the voice list in your account. If the key cannot read voices, the voice does not appear in Vapi search results even though it still exists in ElevenLabs. ElevenLabs returns this error:

```text
The API key you used is missing the permission voices_read to execute this operation.
```

Create an API key in ElevenLabs without endpoint access restrictions, then save it in [Integrations](https://dashboard.vapi.ai/settings/integrations).

#### Your voice library does not sync, or newly added voices never appear

Syncing the library calls your ElevenLabs account with your key. If ElevenLabs rejects the request, the sync fails and no voices are added. Confirm the key still exists in your ElevenLabs account, has not been rotated, and has no endpoint access restrictions.

**Video Tutorial:**
