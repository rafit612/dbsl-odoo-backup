<!-- source: https://docs.vapi.ai/providers/transcriber/google.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Google

> Configure Google as your Vapi assistant's transcriber, including Gemini transcription models and supported languages.

Google provides speech-to-text for Vapi voice agents.

You can use Google through Vapi's default integration, or connect your own account in [Integrations](/providers/integrations).

## Supported capability

| Capability     | Provider value |
| -------------- | -------------- |
| Speech-to-text | `google`       |

## Speech-to-text

Set `transcriber.provider` to `google` and `transcriber.model` to a Gemini model.

```bash
curl -X PATCH "https://api.vapi.ai/assistant/ASSISTANT_ID" \
  -H "Authorization: Bearer $VAPI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "transcriber": { "provider": "google", "model": "gemini-2.0-flash" }
  }'
```

For additional API configuration options, review the [`GoogleTranscriber` fields](/api-reference/assistants/create#request.body.transcriber.GoogleTranscriber) in the Create Assistant API reference.

| Model                 | Model ID                |
| --------------------- | ----------------------- |
| Gemini 2.0 Flash      | `gemini-2.0-flash`      |
| Gemini 2.0 Flash Lite | `gemini-2.0-flash-lite` |
| Gemini 1.5 Pro        | `gemini-1.5-pro`        |

Vapi defaults Google transcription to English. Set `transcriber.language` to `Multilingual` to use multilingual transcription; the value is case-sensitive. Google's [available languages](https://ai.google.dev/gemini-api/docs/models/gemini#available-languages) describe provider-level coverage, while the table below contains the language values accepted by Vapi.

### Supported languages

The following language values are currently accepted by Vapi for this provider.

| Language     | Language value |
| ------------ | -------------- |
| Arabic       | `Arabic`       |
| Bengali      | `Bengali`      |
| Bulgarian    | `Bulgarian`    |
| Chinese      | `Chinese`      |
| Croatian     | `Croatian`     |
| Czech        | `Czech`        |
| Danish       | `Danish`       |
| Dutch        | `Dutch`        |
| English      | `English`      |
| Estonian     | `Estonian`     |
| Finnish      | `Finnish`      |
| French       | `French`       |
| German       | `German`       |
| Greek        | `Greek`        |
| Hebrew       | `Hebrew`       |
| Hindi        | `Hindi`        |
| Hungarian    | `Hungarian`    |
| Indonesian   | `Indonesian`   |
| Italian      | `Italian`      |
| Japanese     | `Japanese`     |
| Korean       | `Korean`       |
| Latvian      | `Latvian`      |
| Lithuanian   | `Lithuanian`   |
| Multilingual | `Multilingual` |
| Norwegian    | `Norwegian`    |
| Polish       | `Polish`       |
| Portuguese   | `Portuguese`   |
| Romanian     | `Romanian`     |
| Russian      | `Russian`      |
| Serbian      | `Serbian`      |
| Slovak       | `Slovak`       |
| Slovenian    | `Slovenian`    |
| Spanish      | `Spanish`      |
| Swahili      | `Swahili`      |
| Swedish      | `Swedish`      |
| Thai         | `Thai`         |
| Turkish      | `Turkish`      |
| Ukrainian    | `Ukrainian`    |
| Vietnamese   | `Vietnamese`   |

## Related

#### [Google language models](/providers/model/gemini)

Configure Google for language models.

#### [Transcriber providers](/providers/transcriber/overview)

Compare every transcriber provider Vapi supports.
