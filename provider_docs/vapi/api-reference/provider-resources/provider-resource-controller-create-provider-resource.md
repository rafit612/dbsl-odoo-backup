<!-- source: https://docs.vapi.ai/api-reference/provider-resources/provider-resource-controller-create-provider-resource.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Create Provider Resource

POST https://api.vapi.ai/provider/{provider}/{resourceName}

Creates a pronunciation-dictionary resource for a supported provider, currently Cartesia or ElevenLabs.

Reference: https://docs.vapi.ai/api-reference/provider-resources/provider-resource-controller-create-provider-resource

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Path parameters

- `provider` (enum, required) — The provider (e.g., 11labs)
  - Allowed values: `cartesia`, `11labs`
- `resourceName` (enum, required) — The resource name (e.g., pronunciation-dictionary)
  - Allowed values: `pronunciation-dictionary`

## Response

### 201

Successfully created provider resource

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

client.provider_resources.provider_resource_controller_create_provider_resource(
    provider="cartesia",
    resource_name="pronunciation-dictionary",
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
    request := &serversdkgo.ProviderResourceControllerCreateProviderResourceRequest{
        Provider: serversdkgo.ProviderResourceControllerCreateProviderResourceRequestProviderCartesia.Ptr(),
        ResourceName: serversdkgo.ProviderResourceControllerCreateProviderResourceRequestResourceNamePronunciationDictionary.Ptr(),
    }
    client.ProviderResources.ProviderResourceControllerCreateProviderResource(
        context.TODO(),
        request,
    )
}

```
