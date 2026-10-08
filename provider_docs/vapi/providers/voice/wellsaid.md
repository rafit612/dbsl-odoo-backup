<!-- source: https://docs.vapi.ai/providers/voice/wellsaid.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# WellSaid

> Connect WellSaid Labs to Vapi to use its studio-quality text-to-speech voices for your voice agent. Covers the models and how to select a voice in the API.

WellSaid is a text-to-speech provider you can use for your voice agent's voice. Connect WellSaid to use its voices on a Vapi assistant. This page covers what WellSaid is and how to select a voice.

## What is WellSaid

WellSaid Labs is a text-to-speech provider that produces studio-quality synthetic voices. On Vapi, you select a WellSaid voice for an assistant.

You can use WellSaid through Vapi's default integration, or use your own WellSaid account by connecting it in [Integrations](/providers/integrations).

## Text-to-speech

Set `voice.provider` to `wellsaid`, `voice.model` to a WellSaid model (`caruso` or `legacy`), and `voice.voiceId` to a voice. WellSaid offers many voices, you can browse and copy a voice's ID from the [Voice Library](/providers/voice/overview).

```bash
curl -X PATCH "https://api.vapi.ai/assistant/ASSISTANT_ID" \
  -H "Authorization: Bearer $VAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "voice": { "provider": "wellsaid", "model": "caruso", "voiceId": "3" }
  }'
```

For additional API configuration options, review the [`WellSaidVoice` fields](/api-reference/assistants/create#request.body.voice.WellSaidVoice) in the Create Assistant API reference.

## Supported languages

WellSaid Labs text-to-speech has no separate language setting. Language is determined by the selected voice. Browse voices in the [Voice Library](/providers/voice/overview).

## Related

#### [Voices](/providers/voice/overview)

Compare every text-to-speech provider Vapi supports.
