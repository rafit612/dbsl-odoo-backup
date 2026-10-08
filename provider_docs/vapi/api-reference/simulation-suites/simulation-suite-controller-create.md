<!-- source: https://docs.vapi.ai/api-reference/simulation-suites/simulation-suite-controller-create.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Create Simulation Suite

POST https://api.vapi.ai/eval/simulation/suite
Content-Type: application/json

Creates a simulation suite, a group of simulations that run together.

Reference: https://docs.vapi.ai/api-reference/simulation-suites/simulation-suite-controller-create

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Body (application/json)

This endpoint expects a CreateSimulationSuiteDTO.

- `name` (string, required) — The display name of the suite.
- `simulationIds` (list of string, required) — The IDs of the simulations included in the suite.
- `slackWebhookUrl` (string, optional) — A Slack incoming-webhook URL notified when the suite runs.
- `targetAssignments` (list of SimulationSuiteTargetAssignment, optional) — The assistants or squads the suite's simulations run against.
- `path` (string, optional, nullable) — Optional folder path for organizing simulation suites. Supports up to 3 levels (e.g., "dept/feature/variant"). Maps to GitOps resource folder structure.

## Response

### 201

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
{
  "name": "Checkout Flow Tests",
  "simulationIds": [
    "string"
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

client.simulation_suites.simulation_suite_controller_create(
    name="Checkout Flow Tests",
    simulation_ids=[
        "string"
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
    request := &serversdkgo.CreateSimulationSuiteDto{
        Name: "Checkout Flow Tests",
        SimulationIds: []string{
            "string",
        },
    }
    client.SimulationSuites.SimulationSuiteControllerCreate(
        context.TODO(),
        request,
    )
}

```
