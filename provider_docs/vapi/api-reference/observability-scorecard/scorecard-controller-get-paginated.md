<!-- source: https://docs.vapi.ai/api-reference/observability-scorecard/scorecard-controller-get-paginated.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# List Scorecards

GET https://api.vapi.ai/observability/scorecard

Returns scorecards for the authenticated organization. Filter results by ID or creation and update timestamps.

Reference: https://docs.vapi.ai/api-reference/observability-scorecard/scorecard-controller-get-paginated

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Query parameters

- `id` (string, optional) — Filters scorecards by ID.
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

- `results` (list of Scorecard, required) — The scorecards returned for the current page.
- `metadata` (PaginationMeta, required) — Pagination metadata for the scorecard result set.

## Types

### Scorecard

A saved scorecard containing its evaluation metrics, scoring conditions, assistant associations, descriptive metadata, and lifecycle information.

- `id` (string, required) — This is the unique identifier for the scorecard.
- `orgId` (string, required) — This is the unique identifier for the org that this scorecard belongs to.
- `createdAt` (datetime, required) — This is the ISO 8601 date-time string of when the scorecard was created.
- `updatedAt` (datetime, required) — This is the ISO 8601 date-time string of when the scorecard was last updated.
- `metrics` (list of ScorecardMetric, required) — These are the metrics that will be used to evaluate the scorecard. Each metric will have a set of conditions and points that will be used to generate the score.
- `name` (string, optional) — This is the name of the scorecard. It is only for user reference and will not be used for any evaluation.
- `description` (string, optional) — This is the description of the scorecard. It is only for user reference and will not be used for any evaluation.
- `assistantIds` (list of string, optional) — These are the assistant IDs that this scorecard is linked to. When linked to assistants, this scorecard will be available for evaluation during those assistants' calls.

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

### ScorecardMetric

A scorecard metric that awards points when a structured output meets its configured conditions.

- `conditions` (list of ScorecardMetricConditionsItems, required) — These are the conditions that will be used to evaluate the scorecard. Each condition will have a comparator, value, and points that will be used to calculate the final score. The points will be added to the overall score if the condition is met. The overall score will be normalized to a 100 point scale to ensure uniformity across different scorecards.
- `structuredOutputId` (string, required) — This is the unique identifier for the structured output that will be used to evaluate the scorecard. The structured output must be of type number or boolean only for now.

### ScorecardMetricConditionsItems

### NumberComparatorScorecardMetricCondition

- `type` (enum, required) — This is the type of the condition. Currently only 'comparator' is supported.
  - Allowed values: `comparator`
- `comparator` (enum, required) — This is the comparator that will be used to compare the result of the structured output with the value specified. Only '=', '!=', '>', '\<', '>=', and '\<=' are supported for number conditions Only '=' is supported for boolean conditions.
  - Allowed values: `=`, `!=`, `>`, `<`, `>=`, `<=`
- `value` (double, required) — This is the value that will be used to compare the result of the structured output with the comparator. If the result of the comparison is true, the points will be added to the overall score.
- `points` (double, required) — These are the points that will be added to the overall score if the condition is met. The points must be between 0 and 100.

### BooleanComparatorScorecardMetricCondition

- `type` (enum, required) — This is the type of the condition. Currently only 'comparator' is supported.
  - Allowed values: `comparator`
- `comparator` (enum, required) — The comparator can only be '=' for boolean conditions.
  - Allowed values: `=`
- `value` (boolean, required) — This is the value that will be used to compare the result of the structured output with the comparator. If the result of the comparison is true, the points will be added to the overall score.
- `points` (double, required) — These are the points that will be added to the overall score if the condition is met. The points must be between 0 and 100.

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
      "metrics": [
        {
          "conditions": [
            {
              "comparator": "=",
              "points": 1.1,
              "type": "comparator",
              "value": 1.1
            }
          ],
          "structuredOutputId": "string"
        }
      ],
      "name": "string",
      "description": "string",
      "assistantIds": [
        "string"
      ]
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

client.observability_scorecard.scorecard_controller_get_paginated()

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
    request := &serversdkgo.ScorecardControllerGetPaginatedRequest{}
    client.ObservabilityScorecard.ScorecardControllerGetPaginated(
        context.TODO(),
        request,
    )
}

```
