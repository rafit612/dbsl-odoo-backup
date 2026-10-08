<!-- source: https://docs.vapi.ai/api-reference/simulation-suites/simulation-suite-controller-update.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Update Simulation Suite

PATCH https://api.vapi.ai/eval/simulation/suite/{id}
Content-Type: application/json

Updates the specified simulation suite.

Reference: https://docs.vapi.ai/api-reference/simulation-suites/simulation-suite-controller-update

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Path parameters

- `id` (string, required) — The unique identifier of the simulation suite.

### Body (application/json)

This endpoint expects an UpdateSimulationSuiteDTO.

- `name` (string, optional) — This is the name of the simulation suite.
- `slackWebhookUrl` (string, optional) — This is the Slack webhook URL for notifications.
- `simulationIds` (list of string, optional) — This is the list of simulation IDs to include in the suite (replaces existing).
- `targetAssignments` (list of SimulationSuiteTargetAssignment, optional) — Optional assistant or squad assignments (replaces existing).
- `path` (string, optional, nullable) — Optional folder path for organizing simulation suites. Supports up to 3 levels (e.g., "dept/feature/variant"). Set to null to remove from folder.

## Response

### 200

- `id` (string, required) — This is the unique identifier for the simulation suite.
- `orgId` (string, required) — This is the unique identifier for the organization this suite belongs to.
- `createdAt` (datetime, required) — This is the ISO 8601 date-time string of when the suite was created.
- `updatedAt` (datetime, required) — This is the ISO 8601 date-time string of when the suite was last updated.
- `name` (string, required) — This is the name of the simulation suite.
- `simulationIds` (list of string, required) — This is the list of simulation IDs in this suite.
- `targetAssignments` (list of SimulationSuiteTargetAssignment, required) — This is the ordered list of assistant or squad assignments for the suite.
- `slackWebhookUrl` (string, optional) — This is the Slack webhook URL for notifications.
- `path` (string, optional, nullable) — Optional folder path for organizing simulation suites. Supports up to 3 levels (e.g., "dept/feature/variant"). Maps to GitOps resource folder structure.

## Types

### SimulationSuiteTargetAssignment

- `targetType` (enum, required) — This is the type of target assigned to the simulation suite.
  - Allowed values: `assistant`, `squad`
- `targetId` (string, required) — This is the unique identifier of the assigned assistant or squad.

## Examples

**Request**

```json
{}
```

**Response**

```json
{
  "id": "string",
  "orgId": "string",
  "createdAt": "2024-01-15T09:30:00Z",
  "updatedAt": "2024-01-15T09:30:00Z",
  "name": "Checkout Flow Tests",
  "simulationIds": [
    "string"
  ],
  "targetAssignments": [
    {
      "targetType": "assistant",
      "targetId": "string"
    }
  ],
  "slackWebhookUrl": "string",
  "path": "string"
}
```

**SDK Code**

```python
from vapi import Vapi

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.simulation_suites.simulation_suite_controller_update(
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
    request := &serversdkgo.UpdateSimulationSuiteDto{
        Id: "id",
    }
    client.SimulationSuites.SimulationSuiteControllerUpdate(
        context.TODO(),
        request,
    )
}

```
