<!-- source: https://docs.vapi.ai/api-reference/structured-outputs/structured-output-controller-create.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Create Structured Output

POST https://api.vapi.ai/structured-output
Content-Type: application/json

Creates a reusable definition for extracting validated data from conversations using an AI model or regular expression.

Reference: https://docs.vapi.ai/api-reference/structured-outputs/structured-output-controller-create

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Body (application/json)

This endpoint expects a CreateStructuredOutputDTO.

- `name` (string, required) — This is the name of the structured output.
- `schema` (JsonSchema, required) — This is the JSON Schema definition for the structured output. This is required when creating a structured output. Defines the structure and validation rules for the data that will be extracted. Supports all JSON Schema features including: - Objects and nested properties - Arrays and array validation - String, number, boolean, and null types - Enums and const values - Validation constraints (min/max, patterns, etc.) - Composition with allOf, anyOf, oneOf
- `type` (enum, optional, default: ai) — This is the type of structured output. - 'ai': Uses an LLM to extract structured data from the conversation (default). - 'regex': Uses a regex pattern to extract data from the transcript without an LLM. Defaults to 'ai' if not specified.
  - Allowed values: `ai`, `regex`
- `regex` (string, optional) — This is the regex pattern to match against the transcript. Simulation evaluations use a canonical transcript built from recorded messages: User: and AI: dialogue, AI: tool_calls: JSON name/arguments records, and AI: tool_call_results: JSON results. System messages are excluded. These fixed labels apply even when custom artifact transcript labels are configured. Tool payloads participate in first-match and all-match extraction in event order. An empty message array falls back to the supplied transcript verbatim. Production-call extraction and call preview use their existing transcripts, so previewing the same output on a simulation's call can return a different result. Only used when type is 'regex'. Supports both raw patterns (e.g. '\d+') and regex literal format (e.g. '/\d+/gi'). Uses RE2 syntax for safety. The result depends on the schema type: - boolean: true if the pattern matches, false otherwise - string: the first match or first capture group - number/integer: the first match parsed as a number - array: all matches
- `model` (CreateStructuredOutputDtoModel, optional) — This is the model that will be used to extract the structured output. To provide your own custom system and user prompts for structured output extraction, populate the messages array with your system and user messages. You can specify liquid templating in your system and user messages. Between the system or user messages, you must reference either 'transcript' or 'messages' with the `{{}}` syntax to access the conversation history. Between the system or user messages, you must reference a variation of the structured output with the `{{}}` syntax to access the structured output definition. i.e.: `{{structuredOutput}}` `{{structuredOutput.name}}` `{{structuredOutput.description}}` `{{structuredOutput.schema}}` If model is not specified, GPT-4.1 will be used by default for extraction, utilizing default system and user prompts. If messages or required fields are not specified, the default system and user prompts will be used.
- `compliancePlan` (ComplianceOverride, optional) — Compliance configuration for this output. Only enable overrides if no sensitive data will be stored.
- `conditions` (list of CreateStructuredOutputDtoConditionsItems, optional, nullable) — These are the conditions that gate the execution of this structured output. Every condition must pass for the structured output to run (AND semantics). When omitted or empty, no user-defined conditions gate this output. Send null to clear a previously saved gate.
- `description` (string, optional) — This is the description of what the structured output extracts. Use this to provide context about what data will be extracted and how it will be used.
- `assistantIds` (list of string, optional) — These are the assistant IDs that this structured output is linked to. When linked to assistants, this structured output will be available for extraction during those assistant's calls.
- `workflowIds` (list of string, optional) — These are the workflow IDs that this structured output is linked to. When linked to workflows, this structured output will be available for extraction during those workflow's execution.

## Response

### 201

- `id` (string, required) — This is the unique identifier for the structured output.
- `orgId` (string, required) — This is the unique identifier for the org that this structured output belongs to.
- `createdAt` (datetime, required) — This is the ISO 8601 date-time string of when the structured output was created.
- `updatedAt` (datetime, required) — This is the ISO 8601 date-time string of when the structured output was last updated.
- `name` (string, required) — This is the name of the structured output.
- `schema` (JsonSchema, required) — This is the JSON Schema definition for the structured output. Defines the structure and validation rules for the data that will be extracted. Supports all JSON Schema features including: - Objects and nested properties - Arrays and array validation - String, number, boolean, and null types - Enums and const values - Validation constraints (min/max, patterns, etc.) - Composition with allOf, anyOf, oneOf
- `type` (enum, optional) — This is the type of structured output. - 'ai': Uses an LLM to extract structured data from the conversation (default). - 'regex': Uses a regex pattern to extract data from the transcript without an LLM.
  - Allowed values: `ai`, `regex`
- `regex` (string, optional) — This is the regex pattern to match against the transcript. Simulation evaluations use a canonical transcript built from recorded messages: User: and AI: dialogue, AI: tool_calls: JSON name/arguments records, and AI: tool_call_results: JSON results. System messages are excluded. These fixed labels apply even when custom artifact transcript labels are configured. Tool payloads participate in first-match and all-match extraction in event order. An empty message array falls back to the supplied transcript verbatim. Production-call extraction and call preview use their existing transcripts, so previewing the same output on a simulation's call can return a different result. Only used when type is 'regex'. Supports both raw patterns (e.g. '\d+') and regex literal format (e.g. '/\d+/gi'). Uses RE2 syntax for safety. The result depends on the schema type: - boolean: true if the pattern matches, false otherwise - string: the first match or first capture group - number/integer: the first match parsed as a number - array: all matches
- `model` (StructuredOutputModel, optional) — This is the model that will be used to extract the structured output. To provide your own custom system and user prompts for structured output extraction, populate the messages array with your system and user messages. You can specify liquid templating in your system and user messages. Between the system or user messages, you must reference either 'transcript' or 'messages' with the `{{}}` syntax to access the conversation history. Between the system or user messages, you must reference a variation of the structured output with the `{{}}` syntax to access the structured output definition. i.e.: `{{structuredOutput}}` `{{structuredOutput.name}}` `{{structuredOutput.description}}` `{{structuredOutput.schema}}` If model is not specified, GPT-4.1 will be used by default for extraction, utilizing default system and user prompts. If messages or required fields are not specified, the default system and user prompts will be used.
- `compliancePlan` (ComplianceOverride, optional) — Compliance configuration for this output. Only enable overrides if no sensitive data will be stored.
- `conditions` (list of StructuredOutputConditionsItems, optional, nullable) — These are the conditions that gate the execution of this structured output. Every condition must pass for the structured output to run (AND semantics). When omitted or empty, no user-defined conditions gate this output. Send null to clear a previously saved gate.
- `description` (string, optional) — This is the description of what the structured output extracts. Use this to provide context about what data will be extracted and how it will be used.
- `assistantIds` (list of string, optional) — These are the assistant IDs that this structured output is linked to. When linked to assistants, this structured output will be available for extraction during those assistant's calls.
- `workflowIds` (list of string, optional) — These are the workflow IDs that this structured output is linked to. When linked to workflows, this structured output will be available for extraction during those workflow's execution.

## Types

### JsonSchema

JSON Schema definition used to describe structured data for extraction, validation, or model output.

- `type` (enum, required) — This is the type of output you'd like. `string`, `number`, `integer`, `boolean` are the primitive types and should be obvious. `array` and `object` are more interesting and quite powerful. They allow you to define nested structures. For `array`, you can define the schema of the items in the array using the `items` property. For `object`, you can define the properties of the object using the `properties` property.
  - Allowed values: `string`, `number`, `integer`, `boolean`, `array`, `object`
- `items` (JsonSchema, optional) — This is required if the type is "array". This is the schema of the items in the array. This is a recursive reference to JsonSchema.
- `properties` (map from string to JsonSchema, optional) — This is required if the type is "object". This specifies the properties of the object. This is a map of property names to JsonSchema objects.
- `description` (string, optional) — This is the description to help the model understand what it needs to output.
- `pattern` (string, optional) — This is the pattern of the string. This is a regex that will be used to validate the data in question. To use a common format, use the `format` property instead. OpenAI documentation: https://platform.openai.com/docs/guides/structured-outputs#supported-properties
- `format` (enum, optional) — This is the format of the string. To pass a regex, use the `pattern` property instead. OpenAI documentation: https://platform.openai.com/docs/guides/structured-outputs?api-mode=chat&type-restrictions=string-restrictions
  - Allowed values: `date-time`, `time`, `date`, `duration`, `email`, `hostname`, `ipv4`, `ipv6`, `uuid`
- `required` (list of string, optional) — This is a list of properties that are required. This only makes sense if the type is "object".
- `enum` (list of string, optional) — This array specifies the allowed values that can be used to restrict the output of the model.
- `title` (string, optional) — This is the title of the schema.

### CreateStructuredOutputDtoModel

This is the model that will be used to extract the structured output. To provide your own custom system and user prompts for structured output extraction, populate the messages array with your system and user messages. You can specify liquid templating in your system and user messages. Between the system or user messages, you must reference either 'transcript' or 'messages' with the `{{}}` syntax to access the conversation history. Between the system or user messages, you must reference a variation of the structured output with the `{{}}` syntax to access the structured output definition. i.e.: `{{structuredOutput}}` `{{structuredOutput.name}}` `{{structuredOutput.description}}` `{{structuredOutput.schema}}` If model is not specified, GPT-4.1 will be used by default for extraction, utilizing default system and user prompts. If messages or required fields are not specified, the default system and user prompts will be used.

### ComplianceOverride

Overrides storage behavior for an output when HIPAA compliance is enabled.

- `forceStoreOnHipaaEnabled` (boolean, optional) — Force storage for this output under HIPAA. Only enable if output contains no sensitive data.

### CreateStructuredOutputDtoConditionsItems

### StructuredOutputModel

This is the model that will be used to extract the structured output. To provide your own custom system and user prompts for structured output extraction, populate the messages array with your system and user messages. You can specify liquid templating in your system and user messages. Between the system or user messages, you must reference either 'transcript' or 'messages' with the `{{}}` syntax to access the conversation history. Between the system or user messages, you must reference a variation of the structured output with the `{{}}` syntax to access the structured output definition. i.e.: `{{structuredOutput}}` `{{structuredOutput.name}}` `{{structuredOutput.description}}` `{{structuredOutput.schema}}` If model is not specified, GPT-4.1 will be used by default for extraction, utilizing default system and user prompts. If messages or required fields are not specified, the default system and user prompts will be used.

### StructuredOutputConditionsItems

### WorkflowOpenAIModel

Workflow model configuration for OpenAI, including model selection, temperature, and maximum output tokens.

- `provider` (enum, required) — This is the provider of the model (`openai`).
  - Allowed values: `openai`
- `model` (enum, required) — This is the OpenAI model that will be used. When using Vapi OpenAI or your own Azure Credentials, you have the option to specify the region for the selected model. This shouldn't be specified unless you have a specific reason to do so. Vapi will automatically find the fastest region that make sense. This is helpful when you are required to comply with Data Residency rules. Learn more about Azure regions here https://azure.microsoft.com/en-us/explore/global-infrastructure/data-residency/.
  - Allowed values: `gpt-5.6-sol`, `gpt-5.6-terra`, `gpt-5.6-luna`, `gpt-5.5`, `chat-latest`, `gpt-5.4`, `gpt-5.4-mini`, `gpt-5.4-nano`, `gpt-5.2`, `gpt-5.2-chat-latest`, `gpt-5.1`, `gpt-5.1-chat-latest`, `gpt-5`, `gpt-5-chat-latest`, `gpt-5-mini`, `gpt-5-nano`, `gpt-4.1-2025-04-14`, `gpt-4.1-mini-2025-04-14`, `gpt-4.1-nano-2025-04-14`, `gpt-4.1`, `gpt-4.1-mini`, `gpt-4.1-nano`, `chatgpt-4o-latest`, `o3`, `o3-mini`, `o4-mini`, `o1-mini`, `o1-mini-2024-09-12`, `gpt-4o-mini-2024-07-18`, `gpt-4o-mini`, `gpt-4o`, `gpt-4o-2024-05-13`, `gpt-4o-2024-08-06`, `gpt-4o-2024-11-20`, `gpt-4-turbo`, `gpt-4-turbo-2024-04-09`, `gpt-4-turbo-preview`, `gpt-4-0125-preview`, `gpt-4-1106-preview`, `gpt-4`, `gpt-4-0613`, `gpt-3.5-turbo`, `gpt-3.5-turbo-0125`, `gpt-3.5-turbo-1106`, `gpt-3.5-turbo-16k`, `gpt-3.5-turbo-0613`, `gpt-5.6-luna:westus3`, `gpt-5.6-terra:westus3`, `gpt-5.6-sol:westus3`, `gpt-5.4:eastus2`, `gpt-5.4:swedencentral`, `gpt-5.4-mini:eastus2`, `gpt-5.4-mini:swedencentral`, `gpt-5.4-nano:eastus2`, `gpt-5.4-nano:swedencentral`, `gpt-5.2:eastus2`, `gpt-5.2:swedencentral`, `gpt-5.1:eastus2`, `gpt-5.1:swedencentral`, `gpt-5:eastus2`, `gpt-5:swedencentral`, `gpt-5:canadaeast`, `gpt-5:eastus`, `gpt-5:westeurope`, `gpt-5:germanywestcentral`, `gpt-5:polandcentral`, `gpt-5:spaincentral`, `gpt-5-mini:eastus2`, `gpt-5-mini:swedencentral`, `gpt-5-mini:westeurope`, `gpt-5-mini:germanywestcentral`, `gpt-5-mini:polandcentral`, `gpt-5-mini:spaincentral`, `gpt-5-nano:eastus2`, `gpt-5-nano:swedencentral`, `gpt-4.1-2025-04-14:westus`, `gpt-4.1-2025-04-14:eastus2`, `gpt-4.1-2025-04-14:eastus`, `gpt-4.1-2025-04-14:westus3`, `gpt-4.1-2025-04-14:northcentralus`, `gpt-4.1-2025-04-14:southcentralus`, `gpt-4.1-2025-04-14:westeurope`, `gpt-4.1-2025-04-14:germanywestcentral`, `gpt-4.1-2025-04-14:polandcentral`, `gpt-4.1-2025-04-14:spaincentral`, `gpt-4.1-mini-2025-04-14:westus`, `gpt-4.1-mini-2025-04-14:eastus2`, `gpt-4.1-mini-2025-04-14:eastus`, `gpt-4.1-mini-2025-04-14:westus3`, `gpt-4.1-mini-2025-04-14:northcentralus`, `gpt-4.1-mini-2025-04-14:southcentralus`, `gpt-4.1-mini-2025-04-14:westeurope`, `gpt-4.1-mini-2025-04-14:germanywestcentral`, `gpt-4.1-mini-2025-04-14:polandcentral`, `gpt-4.1-mini-2025-04-14:spaincentral`, `gpt-4.1-nano-2025-04-14:westus`, `gpt-4.1-nano-2025-04-14:eastus2`, `gpt-4.1-nano-2025-04-14:westus3`, `gpt-4.1-nano-2025-04-14:northcentralus`, `gpt-4.1-nano-2025-04-14:southcentralus`, `gpt-4o-2024-11-20:swedencentral`, `gpt-4o-2024-11-20:westus`, `gpt-4o-2024-11-20:eastus2`, `gpt-4o-2024-11-20:eastus`, `gpt-4o-2024-11-20:westus3`, `gpt-4o-2024-11-20:southcentralus`, `gpt-4o-2024-11-20:westeurope`, `gpt-4o-2024-11-20:germanywestcentral`, `gpt-4o-2024-11-20:polandcentral`, `gpt-4o-2024-11-20:spaincentral`, `gpt-4o-2024-08-06:westus`, `gpt-4o-2024-08-06:westus3`, `gpt-4o-2024-08-06:eastus`, `gpt-4o-2024-08-06:eastus2`, `gpt-4o-2024-08-06:northcentralus`, `gpt-4o-2024-08-06:southcentralus`, `gpt-4o-mini-2024-07-18:westus`, `gpt-4o-mini-2024-07-18:westus3`, `gpt-4o-mini-2024-07-18:eastus`, `gpt-4o-mini-2024-07-18:eastus2`, `gpt-4o-mini-2024-07-18:northcentralus`, `gpt-4o-mini-2024-07-18:southcentralus`, `gpt-4o-2024-05-13:eastus2`, `gpt-4o-2024-05-13:eastus`, `gpt-4o-2024-05-13:northcentralus`, `gpt-4o-2024-05-13:southcentralus`, `gpt-4o-2024-05-13:westus3`, `gpt-4o-2024-05-13:westus`, `gpt-4-turbo-2024-04-09:eastus2`, `gpt-4-0125-preview:eastus`, `gpt-4-0125-preview:northcentralus`, `gpt-4-0125-preview:southcentralus`, `gpt-4-1106-preview:australiaeast`, `gpt-4-1106-preview:canadaeast`, `gpt-4-1106-preview:france`, `gpt-4-1106-preview:india`, `gpt-4-1106-preview:norway`, `gpt-4-1106-preview:swedencentral`, `gpt-4-1106-preview:uk`, `gpt-4-1106-preview:westus`, `gpt-4-1106-preview:westus3`, `gpt-4-0613:canadaeast`, `gpt-3.5-turbo-0125:canadaeast`, `gpt-3.5-turbo-0125:northcentralus`, `gpt-3.5-turbo-0125:southcentralus`, `gpt-3.5-turbo-1106:canadaeast`, `gpt-3.5-turbo-1106:westus`, `gpt-4.1:australiaeast`, `gpt-4o:australiaeast`, `gpt-5.4-mini:australiaeast`
- `messages` (list of OpenAIMessage, optional) — These are the messages used to customize the prompt used for structured output extraction. When provided, these messages replace the default prompts. Message contents support LiquidJS templating with the following variables: * `{{transcript}}` or `{{messages}}` to reference the conversation (one is required) * `{{structuredOutput.name}}`, `{{structuredOutput.description}}`, or `{{structuredOutput.schema}}` to reference the structured output definition (one is required) * `{{systemPrompt}}`, `{{callEndedReason}}`, `{{duration}}`, `{{startedAt}}`, `{{endedAt}}`, and any `assistantOverrides.variableValues` `{{messages}}` is the full message history including tool calls; `{{transcript}}` is the spoken text only, which uses significantly fewer tokens. If not provided, default system and user prompts are used.
- `temperature` (double, optional) — This is the temperature of the model.
- `maxTokens` (double, optional) — This is the max tokens of the model.

### WorkflowAnthropicModel

Workflow model configuration for Anthropic, including model selection, thinking, temperature, and maximum output tokens.

- `provider` (enum, required) — This is the provider of the model (`anthropic`).
  - Allowed values: `anthropic`
- `model` (enum, required) — This is the specific model that will be used.
  - Allowed values: `claude-3-opus-20240229`, `claude-3-sonnet-20240229`, `claude-3-haiku-20240307`, `claude-3-5-sonnet-20240620`, `claude-3-5-sonnet-20241022`, `claude-3-5-haiku-20241022`, `claude-3-7-sonnet-20250219`, `claude-opus-4-20250514`, `claude-opus-4-5-20251101`, `claude-opus-4-6`, `claude-sonnet-4-20250514`, `claude-sonnet-4-5-20250929`, `claude-sonnet-4-6`, `claude-sonnet-5`, `claude-haiku-4-5-20251001`
- `messages` (list of OpenAIMessage, optional) — These are the messages used to customize the prompt used for structured output extraction. When provided, these messages replace the default prompts. Message contents support LiquidJS templating with the following variables: * `{{transcript}}` or `{{messages}}` to reference the conversation (one is required) * `{{structuredOutput.name}}`, `{{structuredOutput.description}}`, or `{{structuredOutput.schema}}` to reference the structured output definition (one is required) * `{{systemPrompt}}`, `{{callEndedReason}}`, `{{duration}}`, `{{startedAt}}`, `{{endedAt}}`, and any `assistantOverrides.variableValues` `{{messages}}` is the full message history including tool calls; `{{transcript}}` is the spoken text only, which uses significantly fewer tokens. If not provided, default system and user prompts are used.
- `thinking` (AnthropicThinkingConfig, optional) — This is the optional configuration for Anthropic's thinking feature. - If provided, `maxTokens` must be greater than `thinking.budgetTokens`.
- `temperature` (double, optional) — This is the temperature of the model.
- `maxTokens` (double, optional) — This is the max tokens of the model.

### WorkflowAnthropicBedrockModel

Workflow model configuration for Anthropic through Amazon Bedrock, including model selection, thinking, temperature, and maximum output tokens.

- `provider` (enum, required) — This is the provider of the model (`anthropic-bedrock`).
  - Allowed values: `anthropic-bedrock`
- `model` (enum, required) — This is the specific model that will be used.
  - Allowed values: `claude-3-opus-20240229`, `claude-3-sonnet-20240229`, `claude-3-haiku-20240307`, `claude-3-5-sonnet-20240620`, `claude-3-5-sonnet-20241022`, `claude-3-5-haiku-20241022`, `claude-3-7-sonnet-20250219`, `claude-opus-4-20250514`, `claude-opus-4-5-20251101`, `claude-opus-4-6`, `claude-sonnet-4-20250514`, `claude-sonnet-4-5-20250929`, `claude-sonnet-4-6`, `claude-haiku-4-5-20251001`, `global.anthropic.claude-haiku-4-5-20251001-v1:0`
- `messages` (list of OpenAIMessage, optional) — These are the messages used to customize the prompt used for structured output extraction. When provided, these messages replace the default prompts. Message contents support LiquidJS templating with the following variables: * `{{transcript}}` or `{{messages}}` to reference the conversation (one is required) * `{{structuredOutput.name}}`, `{{structuredOutput.description}}`, or `{{structuredOutput.schema}}` to reference the structured output definition (one is required) * `{{systemPrompt}}`, `{{callEndedReason}}`, `{{duration}}`, `{{startedAt}}`, `{{endedAt}}`, and any `assistantOverrides.variableValues` `{{messages}}` is the full message history including tool calls; `{{transcript}}` is the spoken text only, which uses significantly fewer tokens. If not provided, default system and user prompts are used.
- `thinking` (AnthropicThinkingConfig, optional) — This is the optional configuration for Anthropic's thinking feature. - If provided, `maxTokens` must be greater than `thinking.budgetTokens`.
- `temperature` (double, optional) — This is the temperature of the model.
- `maxTokens` (double, optional) — This is the max tokens of the model.

### WorkflowGoogleModel

Workflow model configuration for Google, including model selection, temperature, and maximum output tokens.

- `provider` (enum, required) — This is the provider of the model (`google`).
  - Allowed values: `google`
- `model` (enum, required) — This is the name of the model. Ex. cognitivecomputations/dolphin-mixtral-8x7b
  - Allowed values: `gemini-3.5-flash`, `gemini-3.1-flash-lite`, `gemini-3-flash-preview`, `gemini-2.5-pro`, `gemini-2.5-flash`, `gemini-2.5-flash-lite`, `gemini-2.0-flash-thinking-exp`, `gemini-2.0-pro-exp-02-05`, `gemini-2.0-flash`, `gemini-2.0-flash-lite`, `gemini-2.0-flash-exp`, `gemini-2.0-flash-realtime-exp`, `gemini-1.5-flash`, `gemini-1.5-flash-002`, `gemini-1.5-pro`, `gemini-1.5-pro-002`, `gemini-1.0-pro`
- `messages` (list of OpenAIMessage, optional) — These are the messages used to customize the prompt used for structured output extraction. When provided, these messages replace the default prompts. Message contents support LiquidJS templating with the following variables: * `{{transcript}}` or `{{messages}}` to reference the conversation (one is required) * `{{structuredOutput.name}}`, `{{structuredOutput.description}}`, or `{{structuredOutput.schema}}` to reference the structured output definition (one is required) * `{{systemPrompt}}`, `{{callEndedReason}}`, `{{duration}}`, `{{startedAt}}`, `{{endedAt}}`, and any `assistantOverrides.variableValues` `{{messages}}` is the full message history including tool calls; `{{transcript}}` is the spoken text only, which uses significantly fewer tokens. If not provided, default system and user prompts are used.
- `temperature` (double, optional) — This is the temperature of the model.
- `maxTokens` (double, optional) — This is the max tokens of the model.

### WorkflowCustomModel

Workflow model configuration for a custom language model endpoint, including URL, headers, metadata delivery, timeout, model, temperature, and maximum output tokens.

- `provider` (enum, required) — This is the provider of the model (`custom-llm`).
  - Allowed values: `custom-llm`
- `url` (string, required) — These is the URL we'll use for the OpenAI client's `baseURL`. Ex. https://openrouter.ai/api/v1
- `model` (string, required) — This is the name of the model. Ex. cognitivecomputations/dolphin-mixtral-8x7b
- `messages` (list of OpenAIMessage, optional) — These are the messages used to customize the prompt used for structured output extraction. When provided, these messages replace the default prompts. Message contents support LiquidJS templating with the following variables: * `{{transcript}}` or `{{messages}}` to reference the conversation (one is required) * `{{structuredOutput.name}}`, `{{structuredOutput.description}}`, or `{{structuredOutput.schema}}` to reference the structured output definition (one is required) * `{{systemPrompt}}`, `{{callEndedReason}}`, `{{duration}}`, `{{startedAt}}`, `{{endedAt}}`, and any `assistantOverrides.variableValues` `{{messages}}` is the full message history including tool calls; `{{transcript}}` is the spoken text only, which uses significantly fewer tokens. If not provided, default system and user prompts are used.
- `metadataSendMode` (enum, optional) — This determines whether metadata is sent in requests to the custom provider. * `off` will not send any metadata. payload will look like `{ messages }` * `variable` will send `assistant.metadata` as a variable on the payload. payload will look like `{ messages, metadata }` * `destructured` will send `assistant.metadata` fields directly on the payload. payload will look like `{ messages, ...metadata }` Further, `variable` and `destructured` will send `call`, `phoneNumber`, and `customer` objects in the payload. Default is `variable`.
  - Allowed values: `off`, `variable`, `destructured`
- `headers` (WorkflowCustomModelHeaders, optional) — These are the headers we'll use for the OpenAI client's `headers`.
- `timeoutSeconds` (double, optional) — This sets the timeout for the connection to the custom provider without needing to stream any tokens back. Default is 20 seconds.
- `temperature` (double, optional) — This is the temperature of the model.
- `maxTokens` (double, optional) — This is the max tokens of the model.

### MinMessagesCondition

- `type` (enum, required) — This is the type discriminator for the minMessages condition.
  - Allowed values: `minMessages`
- `count` (double, required) — This is the minimum number of conversation messages required for the structured output to run. A count of 0 removes the runtime default minimum, so the structured output runs regardless of how few messages the conversation has.

### MinCallDurationCondition

- `type` (enum, required) — This is the type discriminator for the minCallDuration condition.
  - Allowed values: `minCallDuration`
- `seconds` (double, required) — This is the minimum call duration in seconds required for the structured output to run. When timestamps are unavailable (for example, chat sessions have no call timestamps), this check passes and does not block the structured output.

### EndedReasonCondition

- `type` (enum, required) — This is the type discriminator for the endedReason condition.
  - Allowed values: `endedReason`
- `operator` (enum, required) — This is the membership operator applied against `values`. - 'oneOf': the structured output runs only if the call's ended reason is in `values`. - 'notOneOf': the structured output runs only if the call's ended reason is NOT in `values`.
  - Allowed values: `oneOf`, `notOneOf`
- `values` (list of string, required) — These are the ended reasons compared against the call's ended reason. Any string is accepted so configurations never break when new ended reasons are introduced. Must contain at least one value.

### OpenAIMessage

A conversation message represented in OpenAI chat format.

- `content` (string, required, nullable) — Content of the conversation message.
- `role` (enum, required) — Role associated with the conversation message.
  - Allowed values: `assistant`, `function`, `user`, `system`, `tool`

### AnthropicThinkingConfig

Enables Anthropic extended thinking with a maximum thinking-token budget.

- `type` (enum, required) — Enables Anthropic extended thinking.
  - Allowed values: `enabled`
- `budgetTokens` (double, required) — The maximum number of tokens to allocate for thinking. Must be between 1024 and 100000 tokens.

### WorkflowCustomModelHeaders

These are the headers we'll use for the OpenAI client's `headers`.

## Examples

**Request**

```json
{
  "name": "string",
  "schema": {
    "type": "string"
  }
}
```

**Response**

```json
{
  "id": "string",
  "orgId": "string",
  "createdAt": "2024-01-15T09:30:00Z",
  "updatedAt": "2024-01-15T09:30:00Z",
  "name": "string",
  "schema": {
    "type": "string",
    "items": {
      "type": "string",
      "items": {
        "type": "string",
        "items": {
          "type": "string",
          "items": {
            "type": "string",
            "items": {
              "type": "string",
              "items": {
                "type": "string",
                "items": {
                  "type": "string",
                  "items": {
                    "type": "string",
                    "items": {
                      "type": "string",
                      "items": {
                        "type": "string",
                        "items": {
                          "type": {},
                          "items": {},
                          "properties": {},
                          "description": {},
                          "pattern": {},
                          "format": {},
                          "required": {},
                          "enum": {},
                          "title": {}
                        },
                        "properties": {},
                        "description": "string",
                        "pattern": "string",
                        "format": "date-time",
                        "required": [
                          "string"
                        ],
                        "enum": [
                          "string"
                        ],
                        "title": "string"
                      },
                      "properties": {},
                      "description": "string",
                      "pattern": "string",
                      "format": "date-time",
                      "required": [
                        "string"
                      ],
                      "enum": [
                        "string"
                      ],
                      "title": "string"
                    },
                    "properties": {},
                    "description": "string",
                    "pattern": "string",
                    "format": "date-time",
                    "required": [
                      "string"
                    ],
                    "enum": [
                      "string"
                    ],
                    "title": "string"
                  },
                  "properties": {},
                  "description": "string",
                  "pattern": "string",
                  "format": "date-time",
                  "required": [
                    "string"
                  ],
                  "enum": [
                    "string"
                  ],
                  "title": "string"
                },
                "properties": {},
                "description": "string",
                "pattern": "string",
                "format": "date-time",
                "required": [
                  "string"
                ],
                "enum": [
                  "string"
                ],
                "title": "string"
              },
              "properties": {},
              "description": "string",
              "pattern": "string",
              "format": "date-time",
              "required": [
                "string"
              ],
              "enum": [
                "string"
              ],
              "title": "string"
            },
            "properties": {},
            "description": "string",
            "pattern": "string",
            "format": "date-time",
            "required": [
              "string"
            ],
            "enum": [
              "string"
            ],
            "title": "string"
          },
          "properties": {},
          "description": "string",
          "pattern": "string",
          "format": "date-time",
          "required": [
            "string"
          ],
          "enum": [
            "string"
          ],
          "title": "string"
        },
        "properties": {},
        "description": "string",
        "pattern": "string",
        "format": "date-time",
        "required": [
          "string"
        ],
        "enum": [
          "string"
        ],
        "title": "string"
      },
      "properties": {},
      "description": "string",
      "pattern": "string",
      "format": "date-time",
      "required": [
        "string"
      ],
      "enum": [
        "string"
      ],
      "title": "string"
    },
    "properties": {},
    "description": "string",
    "pattern": "string",
    "format": "date-time",
    "required": [
      "string"
    ],
    "enum": [
      "string"
    ],
    "title": "string"
  },
  "type": "ai",
  "regex": "string",
  "model": {
    "maxTokens": 5030,
    "messages": [
      {
        "content": "string",
        "role": "assistant"
      }
    ],
    "model": "gpt-5.6-sol",
    "provider": "openai",
    "temperature": 1.1
  },
  "compliancePlan": {
    "forceStoreOnHipaaEnabled": false
  },
  "conditions": [
    {
      "count": 4,
      "type": "minMessages"
    },
    {
      "seconds": 10,
      "type": "minCallDuration"
    }
  ],
  "description": "string",
  "assistantIds": [
    "string"
  ],
  "workflowIds": [
    "string"
  ]
}
```

**SDK Code**

```python
from vapi import Vapi, JsonSchema

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.structured_outputs.structured_output_controller_create(
    name="string",
    schema=JsonSchema(
        type="string",
    ),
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
    request := &serversdkgo.CreateStructuredOutputDto{
        Name: "string",
        Schema: &serversdkgo.JsonSchema{
            Type: serversdkgo.JsonSchemaTypeString,
        },
    }
    client.StructuredOutputs.StructuredOutputControllerCreate(
        context.TODO(),
        request,
    )
}

```
