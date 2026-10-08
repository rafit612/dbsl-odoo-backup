<!-- source: https://docs.vapi.ai/api-reference/assistants/assistant-controller-validate-background-sound-url.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Validate Background Sound URL

POST https://api.vapi.ai/assistant/background-sound/validate
Content-Type: application/json

Reference: https://docs.vapi.ai/api-reference/assistants/assistant-controller-validate-background-sound-url

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Body (application/json)

This endpoint expects a ValidateBackgroundSoundUrlDTO.

- `url` (string, required) — This is the background sound URL to validate. The server performs a ranged request and checks that the URL serves a live media file.

## Response

### 200

- `valid` (boolean, required) — Whether the URL currently serves a live media file. When false, calls configured with this URL silently play no background sound.
- `reason` (enum, optional) — Why validation failed. Only present when valid is false.
  - Allowed values: `invalid-url`, `blocked-address`, `unreachable`, `timeout`, `too-many-redirects`, `http-error`, `not-audio`
- `status` (double, optional) — The HTTP status the URL returned, when a response was received.
- `contentType` (string, optional) — The content-type the URL returned, when a response was received.

## Examples

**Request**

```json
{
  "url": "https://example.com/my-sound.mp3"
}
```

**Response**

```json
{
  "valid": true,
  "reason": "invalid-url",
  "status": 1.1,
  "contentType": "string"
}
```

**SDK Code**

```python
from vapi import Vapi

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.assistants.assistant_controller_validate_background_sound_url(
    url="https://example.com/my-sound.mp3",
)

```

```go
package example

import (
    context "context"

    serversdkgo "github.com/VapiAI/server-sdk-go"
    client "github.com/VapiAI/server-sdk-go/client"
    option "github.com/VapiAI/server-sdk-go/option"
)

func do() {
    client := client.NewClient(
        option.WithToken(
            "YOUR_TOKEN_HERE",
        ),
    )
    request := &serversdkgo.ValidateBackgroundSoundUrlDto{
        Url: "https://example.com/my-sound.mp3",
    }
    client.Assistants.AssistantControllerValidateBackgroundSoundUrl(
        context.TODO(),
        request,
    )
}

```
