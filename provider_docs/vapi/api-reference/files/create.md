<!-- source: https://docs.vapi.ai/api-reference/files/create.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Upload File

POST https://api.vapi.ai/file
Content-Type: multipart/form-data

Uploads a file for use with a Vapi knowledge base.

Reference: https://docs.vapi.ai/api-reference/files/create

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Body (multipart/form-data)

This endpoint expects a multipart form containing a file.

- `file` (file, required) — The file to upload.
- `purpose` (enum, optional) — Optional product flow that owns the uploaded file.
- `metadata` (string, optional) — Optional JSON-encoded metadata for multipart uploads.

## Response

### 201

File uploaded successfully

- `id` (string, required) — This is the unique identifier for the file.
- `orgId` (string, required) — This is the unique identifier for the org that this file belongs to.
- `createdAt` (datetime, required) — This is the ISO 8601 date-time string of when the file was created.
- `updatedAt` (datetime, required) — This is the ISO 8601 date-time string of when the file was last updated.
- `object` (enum, optional) — The object type. This is always `file`.
  - Allowed values: `file`
- `status` (enum, optional) — The current processing status of the uploaded file.
  - Allowed values: `processing`, `done`, `failed`
- `name` (string, optional) — This is the name of the file. This is just for your own reference.
- `originalName` (string, optional) — The original name of the uploaded file.
- `bytes` (double, optional) — The size of the uploaded file in bytes.
- `purpose` (string, optional) — The intended use assigned to the uploaded file.
- `mimetype` (string, optional) — The MIME type of the uploaded file.
- `key` (string, optional) — The object-storage key for the uploaded file.
- `path` (string, optional) — The object-storage path for the uploaded file.
- `bucket` (string, optional) — The object-storage bucket containing the uploaded file.
- `url` (string, optional) — The URL used to access the uploaded file.
- `parsedTextUrl` (string, optional) — The URL used to access text extracted from the file.
- `parsedTextBytes` (double, optional) — The size of the extracted text in bytes.
- `metadata` (FileMetadata, optional) — Additional metadata associated with the uploaded file.

## Errors

### 400 Bad Request Error

Invalid file

- `any`

## Types

### FileMetadata

Additional metadata associated with the uploaded file.

## Examples

**Request**

```json
{
  "file": "<file: string>"
}
```

**Response**

```json
{
  "id": "string",
  "orgId": "string",
  "createdAt": "2024-01-15T09:30:00Z",
  "updatedAt": "2024-01-15T09:30:00Z",
  "object": "file",
  "status": "processing",
  "name": "string",
  "originalName": "string",
  "bytes": 1.1,
  "purpose": "string",
  "mimetype": "string",
  "key": "string",
  "path": "string",
  "bucket": "string",
  "url": "string",
  "parsedTextUrl": "string",
  "parsedTextBytes": 1.1,
  "metadata": {}
}
```

**SDK Code**

```python
from vapi import Vapi

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.files.create(
    file="example_file",
)

```

```go
package example

import (
    context "context"
    strings "strings"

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
    request := &serversdkgo.CreateFileDto{
        File: strings.NewReader(
            "",
        ),
    }
    client.Files.Create(
        context.TODO(),
        request,
    )
}

```
