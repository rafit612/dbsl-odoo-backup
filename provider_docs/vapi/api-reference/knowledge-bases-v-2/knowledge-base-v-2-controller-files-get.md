<!-- source: https://docs.vapi.ai/api-reference/knowledge-bases-v-2/knowledge-base-v-2-controller-files-get.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# List files in a Knowledge Base V2

GET https://api.vapi.ai/v2/knowledge-base/{id}/file

Reference: https://docs.vapi.ai/api-reference/knowledge-bases-v-2/knowledge-base-v-2-controller-files-get

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Path parameters

- `id` (string, required) — The unique identifier for the resource.

## Response

### 200

- `list of KnowledgeBaseV2File`

## Types

### KnowledgeBaseV2File

- `id` (string, required)
- `knowledgeBaseV2Id` (string, required)
- `fileId` (string, required)
- `status` (enum, required)
  - Allowed values: `indexing`, `ready`, `failed`
- `createdAt` (datetime, required)
- `updatedAt` (datetime, required)
- `fileName` (string, optional)
- `mimetype` (string, optional)
- `bytes` (double, optional)

## Examples

**Response**

```json
[
  {
    "id": "string",
    "knowledgeBaseV2Id": "string",
    "fileId": "string",
    "status": "indexing",
    "createdAt": "2024-01-15T09:30:00Z",
    "updatedAt": "2024-01-15T09:30:00Z",
    "fileName": "string",
    "mimetype": "string",
    "bytes": 1.1
  }
]
```

**SDK Code**

```python
from vapi import Vapi

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.knowledge_bases_v_2.knowledge_base_v_2_controller_files_get(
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
    request := &serversdkgo.KnowledgeBaseV2ControllerFilesGetRequest{
        Id: "id",
    }
    client.KnowledgeBasesV2.KnowledgeBaseV2ControllerFilesGet(
        context.TODO(),
        request,
    )
}

```
