<!-- source: https://docs.vapi.ai/api-reference/provider-resources/provider-resource-controller-get-provider-resources-paginated.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# List Provider Resources

GET https://api.vapi.ai/provider/{provider}/{resourceName}

Returns a paginated list of provider resources for the authenticated organization. Filter pronunciation dictionaries by provider, resource ID, or creation and update timestamps.

Reference: https://docs.vapi.ai/api-reference/provider-resources/provider-resource-controller-get-provider-resources-paginated

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Path parameters

- `provider` (enum, required) — The provider (e.g., 11labs)
  - Allowed values: `cartesia`, `11labs`
- `resourceName` (enum, required) — The resource name (e.g., pronunciation-dictionary)
  - Allowed values: `pronunciation-dictionary`

### Query parameters

- `id` (string, optional) — Filters provider resources by their resource ID.
- `resourceId` (string, optional) — Filters provider resources by their provider-specific resource ID.
- `page` (double, optional) — This is the page number to return. Defaults to 1.
- `sortOrder` (enum, optional) — This is the sort order for pagination. Defaults to 'DESC'.
  - Allowed values: `ASC`, `DESC`
- `sortBy` (enum, optional) — This is the column to sort by. Defaults to 'createdAt'.
  - Allowed values: `createdAt`, `duration`, `cost`
- `limit` (double, optional) — This is the maximum number of items to return. Defaults to 100.
- `createdAtGt` (datetime, optional) — This will return items where the createdAt is greater than the specified value.
- `createdAtLt` (datetime, optional) — This will return items where the createdAt is less than the specified value.
- `createdAtGe` (datetime, optional) — This will return items where the createdAt is greater than or equal to the specified value.
- `createdAtLe` (datetime, optional) — This will return items where the createdAt is less than or equal to the specified value.
- `updatedAtGt` (datetime, optional) — This will return items where the updatedAt is greater than the specified value.
- `updatedAtLt` (datetime, optional) — This will return items where the updatedAt is less than the specified value.
- `updatedAtGe` (datetime, optional) — This will return items where the updatedAt is greater than or equal to the specified value.
- `updatedAtLe` (datetime, optional) — This will return items where the updatedAt is less than or equal to the specified value.

## Response

### 200

List of provider resources

- `results` (list of ProviderResource, required) — The provider resources returned for the current page.
- `metadata` (PaginationMeta, required) — Pagination metadata for the provider-resource result set.

## Types

### ProviderResource

A provider-managed pronunciation-dictionary resource mirrored in Vapi, including its provider identifiers, resource data, and lifecycle information.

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

### PaginationMeta

Pagination and retention metadata returned with a paginated list of phone numbers.

- `itemsPerPage` (double, required) — The number of phone numbers returned per page.
- `totalItems` (double, required) — The total number of phone numbers matching the request.
- `currentPage` (double, required) — The current page number.
- `totalPages` (double, optional)
- `hasNextPage` (boolean, optional)
- `nextCursor` (string, optional) — Opaque cursor for the next page under keyset pagination (PRO-3163). Pass it back as the `cursor` query param to fetch the next page without an OFFSET scan. Present only when a further page likely exists.
- `sortOrder` (enum, optional)
  - Allowed values: `ASC`, `DESC`
- `itemsBeyondRetention` (boolean, optional) — Whether additional matching phone numbers exist beyond the organization's data-retention window.
- `createdAtLe` (datetime, optional) — The inclusive upper creation-time boundary applied to the result set.
- `createdAtGe` (datetime, optional) — The inclusive lower creation-time boundary applied to the result set.

### ProviderResourceResource

This is the full resource data from the provider's API.

## Examples

**Response**

```json
{
  "results": [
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
  ],
  "metadata": {
    "itemsPerPage": 1.1,
    "totalItems": 1.1,
    "currentPage": 1.1,
    "totalPages": 1.1,
    "hasNextPage": true,
    "nextCursor": "string",
    "sortOrder": "ASC",
    "itemsBeyondRetention": true,
    "createdAtLe": "2024-01-15T09:30:00Z",
    "createdAtGe": "2024-01-15T09:30:00Z"
  }
}
```

**SDK Code**

```python
from vapi import Vapi

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.provider_resources.provider_resource_controller_get_provider_resources_paginated(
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
    request := &serversdkgo.ProviderResourceControllerGetProviderResourcesPaginatedRequest{
        Provider: serversdkgo.ProviderResourceControllerGetProviderResourcesPaginatedRequestProviderCartesia.Ptr(),
        ResourceName: serversdkgo.ProviderResourceControllerGetProviderResourcesPaginatedRequestResourceNamePronunciationDictionary.Ptr(),
    }
    client.ProviderResources.ProviderResourceControllerGetProviderResourcesPaginated(
        context.TODO(),
        request,
    )
}

```
