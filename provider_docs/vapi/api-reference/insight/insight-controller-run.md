<!-- source: https://docs.vapi.ai/api-reference/insight/insight-controller-run.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Run Insight

POST https://api.vapi.ai/reporting/insight/{id}/run
Content-Type: application/json

Runs a saved reporting insight, optionally overriding its time range and response format.

Reference: https://docs.vapi.ai/api-reference/insight/insight-controller-run

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Path parameters

- `id` (string, required) — The unique identifier of the reporting insight.

### Body (application/json)

This endpoint expects an InsightRunDTO.

- `formatPlan` (InsightRunFormatPlan, optional) — Output-formatting instructions applied to the insight run.
- `timeRangeOverride` (InsightTimeRangeWithStep, optional) — This is the optional time range override for the insight. If provided, overrides every field in the insight's timeRange. If this is provided with missing fields, defaults will be used, not the insight's timeRange. start default - "-7d" end default - "now" step default - "day" For Pie and Text Insights, step will be ignored even if provided.
- `assistantId` (string, optional) — Optional runtime assistant scope for dashboards. This is applied to call-table queries without mutating the saved insight.

## Response

### 200

- `id` (string, required) — The unique identifier for the insight run.
- `insightId` (string, required) — The unique identifier for the insight that was run.
- `orgId` (string, required) — The unique identifier for the organization that owns the run.
- `createdAt` (datetime, required) — The ISO 8601 timestamp when the insight run was created.
- `updatedAt` (datetime, required) — The ISO 8601 timestamp when the insight run was last updated.

### 201

- `id` (string, required) — The unique identifier for the insight run.
- `insightId` (string, required) — The unique identifier for the insight that was run.
- `orgId` (string, required) — The unique identifier for the organization that owns the run.
- `createdAt` (datetime, required) — The ISO 8601 timestamp when the insight run was created.
- `updatedAt` (datetime, required) — The ISO 8601 timestamp when the insight run was last updated.

## Types

### InsightRunFormatPlan

Selects whether an insight run returns raw data or Recharts-formatted data.

- `format` (enum, optional) — This is the format of the data to return. If not provided, defaults to "raw". Raw provides the data as fetched from the database, with formulas evaluated. Recharts provides the data in a format that can is ready to be used by recharts.js to render charts.
  - Allowed values: `raw`, `recharts`

### InsightTimeRangeWithStep

Start, end, timezone, and aggregation step used for a time-series insight query.

- `step` (enum, optional) — This is the group by step for aggregation. If not provided, defaults to group by day.
  - Allowed values: `minute`, `hour`, `day`, `week`, `month`, `quarter`, `year`
- `start` (InsightTimeRangeWithStepStart, optional) — This is the start date for the time range. Should be a valid ISO 8601 date-time string or relative time string. If not provided, defaults to the 7 days ago. Relative time strings of the format "-\{number}\{unit}" are allowed. Valid units are: * d: days * h: hours * w: weeks * m: months * y: years
- `end` (InsightTimeRangeWithStepEnd, optional) — This is the end date for the time range. Should be a valid ISO 8601 date-time string or relative time string. If not provided, defaults to now. Relative time strings of the format "-\{number}\{unit}" are allowed. Valid units are: * d: days * h: hours * w: weeks * m: months * y: years
- `timezone` (string, optional) — This is the timezone you want to set for the query. If not provided, defaults to UTC.

### InsightTimeRangeWithStepStart

This is the start date for the time range. Should be a valid ISO 8601 date-time string or relative time string. If not provided, defaults to the 7 days ago. Relative time strings of the format "-\{number}\{unit}" are allowed. Valid units are: * d: days * h: hours * w: weeks * m: months * y: years

### InsightTimeRangeWithStepEnd

This is the end date for the time range. Should be a valid ISO 8601 date-time string or relative time string. If not provided, defaults to now. Relative time strings of the format "-\{number}\{unit}" are allowed. Valid units are: * d: days * h: hours * w: weeks * m: months * y: years

## Examples

### Example 1

**Request**

```json
{}
```

**Response**

```json
{
  "id": "string",
  "insightId": "string",
  "orgId": "string",
  "createdAt": "2024-01-15T09:30:00Z",
  "updatedAt": "2024-01-15T09:30:00Z"
}
```

**SDK Code**

```python
from vapi import Vapi

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.insight.insight_controller_run(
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
    request := &serversdkgo.InsightRunDto{
        Id: "id",
    }
    client.Insight.InsightControllerRun(
        context.TODO(),
        request,
    )
}

```

### Example 2

**Request**

```json
{}
```

**Response**

```json
{
  "id": "string",
  "insightId": "string",
  "orgId": "string",
  "createdAt": "2024-01-15T09:30:00Z",
  "updatedAt": "2024-01-15T09:30:00Z"
}
```

**SDK Code**

```python
from vapi import Vapi

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.insight.insight_controller_run(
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
    request := &serversdkgo.InsightRunDto{
        Id: "id",
    }
    client.Insight.InsightControllerRun(
        context.TODO(),
        request,
    )
}

```
