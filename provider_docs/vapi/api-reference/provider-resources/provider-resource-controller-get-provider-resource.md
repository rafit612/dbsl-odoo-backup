<!-- source: https://docs.vapi.ai/api-reference/provider-resources/provider-resource-controller-get-provider-resource.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Get Provider Resource

GET https://api.vapi.ai/provider/{provider}/{resourceName}/{id}

Returns the provider resource identified by its Vapi resource ID.

Reference: https://docs.vapi.ai/api-reference/provider-resources/provider-resource-controller-get-provider-resource

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Path parameters

- `provider` (enum, required) — The provider (e.g., 11labs)
  - Allowed values: `cartesia`, `11labs`
- `resourceName` (enum, required) — The resource name (e.g., pronunciation-dictionary)
  - Allowed values: `pronunciation-dictionary`
- `id` (string, required) — The unique identifier of the provider resource.

## Response

### 200

Successfully retrieved provider resource

- `id` (string, required) — This is the unique identifier for the provider resource.
- `orgId` (string, required) — This is the unique identifier for the org that this provider resource belongs to.
- `createdAt` (datetime, required) — This is the ISO 8601 date-time string of when the provider resource was created.
- `updatedAt` (datetime, required) — This is the ISO 8601 date-time string of when the provider resource was last updated.
- `provider` (enum, required) — This is the provider that manages this resource.
  - Allowed values: `cartesia`, `11labs`
- `resourceName` (enum, required) — This is the name/type of the resource.
  - Allowed values: `pronunciation-dictionary`
- `resourceId` (string, required) — This is the provider-specific identifier for the resource.
- `resource` (ProviderResourceResource, required) — This is the full resource data from the provider's API.

## Errors

### 404 Not Found Error

Provider resource not found

- `any`

## Types

### ProviderResourceResource

This is the full resource data from the provider's API.

## Examples

**Response**

```json
{
  "id": "string",
  "orgId": "string",
  "createdAt": "2024-01-15T09:30:00Z",
  "updatedAt": "2024-01-15T09:30:00Z",
  "provider": "cartesia",
  "resourceName": "pronunciation-dictionary",
  "resourceId": "string",
  "resource": {}
}
```

**SDK Code**

```python
from vapi import Vapi

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.provider_resources.provider_resource_controller_get_provider_resource(
    provider="cartesia",
    resource_name="pronunciation-dictionary",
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
    request := &serversdkgo.ProviderResourceControllerGetProviderResourceRequest{
        Provider: serversdkgo.ProviderResourceControllerGetProviderResourceRequestProviderCartesia.Ptr(),
        ResourceName: serversdkgo.ProviderResourceControllerGetProviderResourceRequestResourceNamePronunciationDictionary.Ptr(),
        Id: "id",
    }
    client.ProviderResources.ProviderResourceControllerGetProviderResource(
        context.TODO(),
        request,
    )
}

```
