<!-- source: https://docs.vapi.ai/api-reference/calls/call-artifact-controller-assistant-recording-download.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Download Call Assistant Recording

GET https://api.vapi.ai/call/{id}/assistant-recording

Reference: https://docs.vapi.ai/api-reference/calls/call-artifact-controller-assistant-recording-download

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Path parameters

- `id` (string, required) — Call ID

## Errors

### 401 Unauthorized Error

Unauthorized — missing or invalid API token.

- `any`

### 404 Not Found Error

Artifact not found.

- `any`

## Examples

**Response**

```json
{}
```

**SDK Code**

```python
from vapi import Vapi

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.calls.call_artifact_controller_assistant_recording_download(
    id="id",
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
    request := &serversdkgo.CallArtifactControllerAssistantRecordingDownloadRequest{
        Id: "id",
    }
    client.Calls.CallArtifactControllerAssistantRecordingDownload(
        context.TODO(),
        request,
    )
}

```
