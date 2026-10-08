<!-- source: https://docs.vapi.ai/api-reference/simulations/simulation-controller-create.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Create Simulation

POST https://api.vapi.ai/eval/simulation
Content-Type: application/json

Creates a simulation by pairing a scenario with a personality.

Reference: https://docs.vapi.ai/api-reference/simulations/simulation-controller-create

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Body (application/json)

This endpoint expects a CreateSimulationDTO.

- `scenarioId` (string, required) — The ID of the scenario to run.
- `personalityId` (string, required) — The ID of the personality the AI tester uses.
- `name` (string, optional) — Optional display name for the simulation.
- `path` (string, optional, nullable) — Optional folder path for organizing simulations. Supports up to 3 levels (e.g., "dept/feature/variant"). Maps to GitOps resource folder structure.

## Response

### 201

- `id` (string, required) — This is the unique identifier for the simulation.
- `orgId` (string, required) — This is the unique identifier for the organization this simulation belongs to.
- `createdAt` (datetime, required) — This is the ISO 8601 date-time string of when the simulation was created.
- `updatedAt` (datetime, required) — This is the ISO 8601 date-time string of when the simulation was last updated.
- `scenarioId` (string, required) — This is the ID of the scenario to use for this simulation.
- `personalityId` (string, required) — This is the ID of the personality to use for this simulation.
- `name` (string, optional) — This is an optional friendly name for the simulation.
- `path` (string, optional, nullable) — Optional folder path for organizing simulations. Supports up to 3 levels (e.g., "dept/feature/variant"). Maps to GitOps resource folder structure.

## Examples

**Request**

```json
{
  "scenarioId": "string",
  "personalityId": "string"
}
```

**Response**

```json
{
  "id": "string",
  "orgId": "string",
  "createdAt": "2024-01-15T09:30:00Z",
  "updatedAt": "2024-01-15T09:30:00Z",
  "scenarioId": "string",
  "personalityId": "string",
  "name": "Eligible Path with Confused User",
  "path": "string"
}
```

**SDK Code**

```python
from vapi import Vapi

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.simulations.simulation_controller_create(
    scenario_id="string",
    personality_id="string",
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
    request := &serversdkgo.CreateSimulationDto{
        ScenarioId: "string",
        PersonalityId: "string",
    }
    client.Simulations.SimulationControllerCreate(
        context.TODO(),
        request,
    )
}

```
