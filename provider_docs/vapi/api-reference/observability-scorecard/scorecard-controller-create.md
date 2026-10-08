<!-- source: https://docs.vapi.ai/api-reference/observability-scorecard/scorecard-controller-create.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Create Scorecard

POST https://api.vapi.ai/observability/scorecard
Content-Type: application/json

Creates a scorecard containing metrics, scoring conditions, and optional links to assistants whose calls should be evaluated.

Reference: https://docs.vapi.ai/api-reference/observability-scorecard/scorecard-controller-create

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Body (application/json)

This endpoint expects a CreateScorecardDTO.

- `metrics` (list of ScorecardMetric, required) — These are the metrics that will be used to evaluate the scorecard. Each metric will have a set of conditions and points that will be used to generate the score.
- `name` (string, optional) — This is the name of the scorecard. It is only for user reference and will not be used for any evaluation.
- `description` (string, optional) — This is the description of the scorecard. It is only for user reference and will not be used for any evaluation.
- `assistantIds` (list of string, optional) — These are the assistant IDs that this scorecard is linked to. When linked to assistants, this scorecard will be available for evaluation during those assistants' calls.

## Response

### 201

- `id` (string, required) — This is the unique identifier for the scorecard.
- `orgId` (string, required) — This is the unique identifier for the org that this scorecard belongs to.
- `createdAt` (datetime, required) — This is the ISO 8601 date-time string of when the scorecard was created.
- `updatedAt` (datetime, required) — This is the ISO 8601 date-time string of when the scorecard was last updated.
- `metrics` (list of ScorecardMetric, required) — These are the metrics that will be used to evaluate the scorecard. Each metric will have a set of conditions and points that will be used to generate the score.
- `name` (string, optional) — This is the name of the scorecard. It is only for user reference and will not be used for any evaluation.
- `description` (string, optional) — This is the description of the scorecard. It is only for user reference and will not be used for any evaluation.
- `assistantIds` (list of string, optional) — These are the assistant IDs that this scorecard is linked to. When linked to assistants, this scorecard will be available for evaluation during those assistants' calls.

## Types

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

**Request**

```json
{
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
  ]
}
```

**Response**

```json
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
```

**SDK Code**

```python
from vapi import Vapi, ScorecardMetric, NumberComparatorScorecardMetricCondition

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.observability_scorecard.scorecard_controller_create(
    metrics=[
        ScorecardMetric(
            conditions=[
                NumberComparatorScorecardMetricCondition(
                    type="comparator",
                    comparator="=",
                    value=1.1,
                    points=1.1,
                )
            ],
            structured_output_id="string",
        )
    ],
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
    request := &serversdkgo.CreateScorecardDto{
        Metrics: []*serversdkgo.ScorecardMetric{
            &serversdkgo.ScorecardMetric{
                Conditions: []*serversdkgo.ScorecardMetricConditionsItem{
                    &serversdkgo.ScorecardMetricConditionsItem{
                        NumberComparatorScorecardMetricCondition: &serversdkgo.NumberComparatorScorecardMetricCondition{
                            Comparator: serversdkgo.NumberComparatorScorecardMetricConditionComparatorEqualTo,
                            Points: 1.1,
                            Type: serversdkgo.NumberComparatorScorecardMetricConditionTypeComparator,
                            Value: 1.1,
                        },
                    },
                },
                StructuredOutputId: "string",
            },
        },
    }
    client.ObservabilityScorecard.ScorecardControllerCreate(
        context.TODO(),
        request,
    )
}

```
