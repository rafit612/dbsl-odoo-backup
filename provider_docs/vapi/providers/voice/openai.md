<!-- source: https://docs.vapi.ai/providers/voice/openai.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# OpenAI

> Configure OpenAI as your Vapi assistant's text-to-speech provider, including TTS models and voice selection.

OpenAI provides text-to-speech for Vapi voice agents.

You can use OpenAI through Vapi's default integration, or connect your own account in [Integrations](/providers/integrations).

## Supported capability

| Capability     | Provider value |
| -------------- | -------------- |
| Text-to-speech | `openai`       |

## Text-to-speech

Set `voice.provider` to `openai`, `voice.model` to a TTS model (`tts-1`, `tts-1-hd`, or `gpt-4o-mini-tts`), and `voice.voiceId` to a voice. Browse and copy a voice's ID from the [Voice Library](/providers/voice/overview); the default voice is `alloy`.

```bash
curl -X PATCH "https://api.vapi.ai/assistant/ASSISTANT_ID" \
  -H "Authorization: Bearer $VAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "voice": { "provider": "openai", "model": "gpt-4o-mini-tts", "voiceId": "alloy" }
  }'
```

For additional API configuration options, review the [`OpenAIVoice` fields](/api-reference/assistants/create#request.body.voice.OpenAIVoice) in the Create Assistant API reference.

## Supported languages

OpenAI text-to-speech has no separate language setting. The model speaks the language of the input text.

## Related

#### [OpenAI language models](/providers/model/openai)

Configure OpenAI for language models.

#### [OpenAI speech-to-text](/providers/transcriber/openai)

Configure OpenAI for speech-to-text.

#### [Voice providers](/providers/voice/overview)

Compare every voice provider Vapi supports.
