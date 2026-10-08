<!-- source: https://docs.vapi.ai/api-reference/simulation-runs/simulation-run-controller-generate-suggestions.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Generate Improvement Suggestions

POST https://api.vapi.ai/eval/simulation/run/{id}/item/{itemId}/generate

Generates AI suggestions for improving the assistant or squad's system prompt, tools, and scenarios, based on the specified run item.

Reference: https://docs.vapi.ai/api-reference/simulation-runs/simulation-run-controller-generate-suggestions

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Path parameters

- `id` (string, required) — The unique identifier of the simulation run.
- `itemId` (string, required) — The unique identifier of the run item.

### Query parameters

- `force` (string, required) — Set to the string `true` to regenerate improvement suggestions even if they already exist.
- `persist` (string, optional)

## Examples

**Response**

```json
{}
```

**SDK Code**

```python
from vapi import Vapi

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.simulation_runs.simulation_run_controller_generate_suggestions(
    id="id",
    item_id="itemId",
    force="force",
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
    request := &serversdkgo.SimulationRunControllerGenerateSuggestionsRequest{
        Id: "id",
        ItemId: "itemId",
        Force: "force",
    }
    client.SimulationRuns.SimulationRunControllerGenerateSuggestions(
        context.TODO(),
        request,
    )
}

```
