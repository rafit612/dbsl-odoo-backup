<!-- source: https://docs.vapi.ai/assistants/model-intelligence/overview.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Model Intelligence for transcribers, models, and voices

> Model Intelligence helps you choose transcribers, models, and voices with curated presets and weekly refreshed performance metrics for latency, cost, and quality.

Model Intelligence is a Vapi feature that helps you choose the transcriber, model, and voice for your assistant. Choose a preset for a strong default combination or compare every option using weekly refreshed performance metrics.

## Key concepts

| Term                    | Definition                                                                                            |
| ----------------------- | ----------------------------------------------------------------------------------------------------- |
| **Model Presets**       | Curated configurations that bundle a transcriber, model, and voice tuned for one goal.                |
| **Performance metrics** | The latency, cost, and quality metrics shown on every component, so you can compare options directly. |
| **Customized**          | The state an assistant moves to when you change any single component away from its preset.            |

## How it works

When building a voice agent, Vapi orchestrates the transcriber, model, and voice. You can swap each component for any supported provider and model, which gives you flexibility when building an assistant.

**Model Presets** bundle the three components into a curated combination. Choose **Balanced**, **High Intelligence**, **Ultra Fast**, or **Cost Saver** based on your goal. Presets provide a dependable setup without requiring you to tune each component.

**Performance metrics** show latency, cost, and quality data for every transcriber, model, and voice. The data appears on component panels and the dropdown menu for each component. Use it to compare options and build the combination your assistant needs. See the [performance metrics reference](/assistants/model-intelligence/metrics-methodology) for how each metric is sourced and calculated.

If you change one component from its preset, the assistant moves to **Customized**. Every other preset setting remains unchanged, and you can continue editing any component.

## Start with presets and optimize with performance metrics

[Model Presets](/assistants/model-intelligence/presets) give you a dependable starting point when you do not know which component to choose. [Performance metrics](/assistants/model-intelligence/metrics-methodology) help you compare options and optimize your configuration with data instead of guessing.

## Related

#### [Model Presets for transcribers, models, and voices](/assistants/model-intelligence/presets)

See all four presets, when to use each, and how to apply or customize one.

#### [Performance metrics and methodology reference](/assistants/model-intelligence/metrics-methodology)

How every latency, cost, and quality metric is sourced.
