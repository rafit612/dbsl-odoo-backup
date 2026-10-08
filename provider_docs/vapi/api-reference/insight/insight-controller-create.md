<!-- source: https://docs.vapi.ai/api-reference/insight/insight-controller-create.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Create Insight

POST https://api.vapi.ai/reporting/insight
Content-Type: application/json

Creates a saved reporting insight that queries call data and presents the results as a bar chart, pie chart, line chart, or text value.

Reference: https://docs.vapi.ai/api-reference/insight/insight-controller-create

## Authentication

- `Authorization` header (bearer token, required) — Authenticate server-side requests with a private Vapi API key. Create or copy a key from the [Vapi Dashboard](https://dashboard.vapi.ai) and send it in the `Authorization` header as `Bearer <token>`. Keep private API keys out of client-side code and public repositories.

## Request

### Body (application/json)

This endpoint expects an Insight_InsightController_create_Request.

- `Insight_InsightController_create_Request`
  - `type`: `bar` (bar)
    - `queries` (list of ReportingInsightPreviewPostRequestBodyContentApplicationJsonSchemaDiscriminatorMappingBarQueriesItems, required) — These are the queries to run to generate the insight.
    - `formulas` (list of InsightFormula, optional) — Formulas are mathematical expressions applied on the data returned by the queries to transform them before being used to create the insight. The formulas needs to be a valid mathematical expression, supported by MathJS - [https://mathjs.org/docs/expressions/syntax.html](https://mathjs.org/docs/expressions/syntax.html) A formula is created by using the query names as the variable. The formulas must contain at least one query name in the LiquidJS format \{\{query\_name}} or \{\{\['query name']}} which will be substituted with the query result. For example, if you have 2 queries, 'Was Booking Made' and 'Average Call Duration', you can create a formula like this: ``` {{['Query 1']}} / {{['Query 2']}} * 100 ``` ``` ({{[Query 1]}} * 10) + {{[Query 2]}} ``` This will take the You can also use the query names as the variable in the formula.
    - `groupBy` (enum, optional) — This is the group by column for the insight when table is `call`. These are the columns to group the results by. All results are grouped by the time range step by default.
      - Allowed values: `assistantId`, `workflowId`, `squadId`, `phoneNumberId`, `type`, `endedReason`, `customerNumber`, `campaignId`, `artifact.structuredOutputs[OutputID]`
    - `metadata` (BarInsightMetadata, optional) — This is the metadata for the insight.
    - `name` (string, optional) — This is the name of the Insight.
    - `timeRange` (InsightTimeRangeWithStep, optional) — The time range and interval used to aggregate the bar-chart data.
  - `type`: `pie` (pie)
    - `queries` (list of ReportingInsightPreviewPostRequestBodyContentApplicationJsonSchemaDiscriminatorMappingPieQueriesItems, required) — These are the queries to run to generate the insight.
    - `formulas` (list of InsightFormula, optional) — Formulas are mathematical expressions applied on the data returned by the queries to transform them before being used to create the insight. The formulas needs to be a valid mathematical expression, supported by MathJS - [https://mathjs.org/docs/expressions/syntax.html](https://mathjs.org/docs/expressions/syntax.html) A formula is created by using the query names as the variable. The formulas must contain at least one query name in the LiquidJS format \{\{query\_name}} or \{\{\['query name']}} which will be substituted with the query result. For example, if you have 2 queries, 'Was Booking Made' and 'Average Call Duration', you can create a formula like this: ``` {{['Query 1']}} / {{['Query 2']}} * 100 ``` ``` ({{[Query 1]}} * 10) + {{[Query 2]}} ``` This will take the You can also use the query names as the variable in the formula.
    - `groupBy` (enum, optional) — This is the group by column for the insight when table is `call`. These are the columns to group the results by. All results are grouped by the time range step by default.
      - Allowed values: `assistantId`, `workflowId`, `squadId`, `phoneNumberId`, `type`, `endedReason`, `customerNumber`, `campaignId`, `artifact.structuredOutputs[OutputID]`
    - `name` (string, optional) — This is the name of the Insight.
    - `timeRange` (InsightTimeRange, optional) — The time range used to query the pie-chart data.
  - `type`: `line` (line)
    - `queries` (list of ReportingInsightPreviewPostRequestBodyContentApplicationJsonSchemaDiscriminatorMappingLineQueriesItems, required) — These are the queries to run to generate the insight.
    - `formulas` (list of InsightFormula, optional) — Formulas are mathematical expressions applied on the data returned by the queries to transform them before being used to create the insight. The formulas needs to be a valid mathematical expression, supported by MathJS - [https://mathjs.org/docs/expressions/syntax.html](https://mathjs.org/docs/expressions/syntax.html) A formula is created by using the query names as the variable. The formulas must contain at least one query name in the LiquidJS format \{\{query\_name}} or \{\{\['query name']}} which will be substituted with the query result. For example, if you have 2 queries, 'Was Booking Made' and 'Average Call Duration', you can create a formula like this: ``` {{['Query 1']}} / {{['Query 2']}} * 100 ``` ``` ({{[Query 1]}} * 10) + {{[Query 2]}} ``` This will take the You can also use the query names as the variable in the formula.
    - `groupBy` (enum, optional) — This is the group by column for the insight when table is `call`. These are the columns to group the results by. All results are grouped by the time range step by default.
      - Allowed values: `assistantId`, `workflowId`, `squadId`, `phoneNumberId`, `type`, `endedReason`, `customerNumber`, `campaignId`, `artifact.structuredOutputs[OutputID]`
    - `metadata` (LineInsightMetadata, optional) — This is the metadata for the insight.
    - `name` (string, optional) — This is the name of the Insight.
    - `timeRange` (InsightTimeRangeWithStep, optional) — The time range and interval used to aggregate the line-chart data.
  - `type`: `text` (text)
    - `queries` (list of ReportingInsightPreviewPostRequestBodyContentApplicationJsonSchemaDiscriminatorMappingTextQueriesItems, required) — These are the queries to run to generate the insight. For Text Insights, we only allow a single query, or require a formula if multiple queries are provided
    - `formula` (ReportingInsightPreviewPostRequestBodyContentApplicationJsonSchemaDiscriminatorMappingTextFormula, optional) — Formulas are mathematical expressions applied on the data returned by the queries to transform them before being used to create the insight. The formulas needs to be a valid mathematical expression, supported by MathJS - [https://mathjs.org/docs/expressions/syntax.html](https://mathjs.org/docs/expressions/syntax.html) A formula is created by using the query names as the variable. The formulas must contain at least one query name in the LiquidJS format \{\{query\_name}} or \{\{\['query name']}} which will be substituted with the query result. For example, if you have 2 queries, 'Was Booking Made' and 'Average Call Duration', you can create a formula like this: ``` {{['Query 1']}} / {{['Query 2']}} * 100 ``` ``` ({{[Query 1]}} * 10) + {{[Query 2]}} ``` This will take the You can also use the query names as the variable in the formula.
    - `name` (string, optional) — This is the name of the Insight.
    - `timeRange` (InsightTimeRange, optional) — The time range used to query the text-value data.

## Response

### 201

- `Insight_InsightController_create_Response_201`
  - `type`: `bar` (bar)
    - `createdAt` (datetime, required) — This is the ISO 8601 date-time string of when the Insight was created.
    - `id` (string, required) — This is the unique identifier for the Insight.
    - `orgId` (string, required) — This is the unique identifier for the org that this Insight belongs to.
    - `queries` (list of ReportingInsightIdPatchResponsesContentApplicationJsonSchemaDiscriminatorMappingBarQueriesItems, required) — These are the queries to run to generate the insight.
    - `updatedAt` (datetime, required) — This is the ISO 8601 date-time string of when the Insight was last updated.
    - `formulas` (list of InsightFormula, optional) — Formulas are mathematical expressions applied on the data returned by the queries to transform them before being used to create the insight. The formulas needs to be a valid mathematical expression, supported by MathJS - [https://mathjs.org/docs/expressions/syntax.html](https://mathjs.org/docs/expressions/syntax.html) A formula is created by using the query names as the variable. The formulas must contain at least one query name in the LiquidJS format \{\{query\_name}} or \{\{\['query name']}} which will be substituted with the query result. For example, if you have 2 queries, 'Was Booking Made' and 'Average Call Duration', you can create a formula like this: ``` {{['Query 1']}} / {{['Query 2']}} * 100 ``` ``` ({{[Query 1]}} * 10) + {{[Query 2]}} ``` This will take the You can also use the query names as the variable in the formula.
    - `groupBy` (enum, optional) — This is the group by column for the insight when table is `call`. These are the columns to group the results by. All results are grouped by the time range step by default.
      - Allowed values: `assistantId`, `workflowId`, `squadId`, `phoneNumberId`, `type`, `endedReason`, `customerNumber`, `campaignId`, `artifact.structuredOutputs[OutputID]`
    - `metadata` (BarInsightMetadata, optional) — This is the metadata for the insight.
    - `name` (string, optional) — This is the name of the Insight.
    - `systemKey` (string, optional) — Stable server-owned identifier for system-created insights.
    - `timeRange` (InsightTimeRangeWithStep, optional) — The time range and interval used to aggregate the bar-chart data.
  - `type`: `pie` (pie)
    - `createdAt` (datetime, required) — This is the ISO 8601 date-time string of when the Insight was created.
    - `id` (string, required) — This is the unique identifier for the Insight.
    - `orgId` (string, required) — This is the unique identifier for the org that this Insight belongs to.
    - `queries` (list of ReportingInsightIdPatchResponsesContentApplicationJsonSchemaDiscriminatorMappingPieQueriesItems, required) — These are the queries to run to generate the insight.
    - `updatedAt` (datetime, required) — This is the ISO 8601 date-time string of when the Insight was last updated.
    - `formulas` (list of InsightFormula, optional) — Formulas are mathematical expressions applied on the data returned by the queries to transform them before being used to create the insight. The formulas needs to be a valid mathematical expression, supported by MathJS - [https://mathjs.org/docs/expressions/syntax.html](https://mathjs.org/docs/expressions/syntax.html) A formula is created by using the query names as the variable. The formulas must contain at least one query name in the LiquidJS format \{\{query\_name}} or \{\{\['query name']}} which will be substituted with the query result. For example, if you have 2 queries, 'Was Booking Made' and 'Average Call Duration', you can create a formula like this: ``` {{['Query 1']}} / {{['Query 2']}} * 100 ``` ``` ({{[Query 1]}} * 10) + {{[Query 2]}} ``` This will take the You can also use the query names as the variable in the formula.
    - `groupBy` (enum, optional) — This is the group by column for the insight when table is `call`. These are the columns to group the results by. All results are grouped by the time range step by default.
      - Allowed values: `assistantId`, `workflowId`, `squadId`, `phoneNumberId`, `type`, `endedReason`, `customerNumber`, `campaignId`, `artifact.structuredOutputs[OutputID]`
    - `name` (string, optional) — This is the name of the Insight.
    - `systemKey` (string, optional) — Stable server-owned identifier for system-created insights.
    - `timeRange` (InsightTimeRange, optional) — The time range used to query the pie-chart data.
  - `type`: `line` (line)
    - `createdAt` (datetime, required) — This is the ISO 8601 date-time string of when the Insight was created.
    - `id` (string, required) — This is the unique identifier for the Insight.
    - `orgId` (string, required) — This is the unique identifier for the org that this Insight belongs to.
    - `queries` (list of ReportingInsightIdPatchResponsesContentApplicationJsonSchemaDiscriminatorMappingLineQueriesItems, required) — These are the queries to run to generate the insight.
    - `updatedAt` (datetime, required) — This is the ISO 8601 date-time string of when the Insight was last updated.
    - `formulas` (list of InsightFormula, optional) — Formulas are mathematical expressions applied on the data returned by the queries to transform them before being used to create the insight. The formulas needs to be a valid mathematical expression, supported by MathJS - [https://mathjs.org/docs/expressions/syntax.html](https://mathjs.org/docs/expressions/syntax.html) A formula is created by using the query names as the variable. The formulas must contain at least one query name in the LiquidJS format \{\{query\_name}} or \{\{\['query name']}} which will be substituted with the query result. For example, if you have 2 queries, 'Was Booking Made' and 'Average Call Duration', you can create a formula like this: ``` {{['Query 1']}} / {{['Query 2']}} * 100 ``` ``` ({{[Query 1]}} * 10) + {{[Query 2]}} ``` This will take the You can also use the query names as the variable in the formula.
    - `groupBy` (enum, optional) — This is the group by column for the insight when table is `call`. These are the columns to group the results by. All results are grouped by the time range step by default.
      - Allowed values: `assistantId`, `workflowId`, `squadId`, `phoneNumberId`, `type`, `endedReason`, `customerNumber`, `campaignId`, `artifact.structuredOutputs[OutputID]`
    - `metadata` (LineInsightMetadata, optional) — This is the metadata for the insight.
    - `name` (string, optional) — This is the name of the Insight.
    - `systemKey` (string, optional) — Stable server-owned identifier for system-created insights.
    - `timeRange` (InsightTimeRangeWithStep, optional) — The time range and interval used to aggregate the line-chart data.
  - `type`: `text` (text)
    - `createdAt` (datetime, required) — This is the ISO 8601 date-time string of when the Insight was created.
    - `id` (string, required) — This is the unique identifier for the Insight.
    - `orgId` (string, required) — This is the unique identifier for the org that this Insight belongs to.
    - `queries` (list of ReportingInsightIdPatchResponsesContentApplicationJsonSchemaDiscriminatorMappingTextQueriesItems, required) — These are the queries to run to generate the insight. For Text Insights, we only allow a single query, or require a formula if multiple queries are provided
    - `updatedAt` (datetime, required) — This is the ISO 8601 date-time string of when the Insight was last updated.
    - `formula` (ReportingInsightIdPatchResponsesContentApplicationJsonSchemaDiscriminatorMappingTextFormula, optional) — Formulas are mathematical expressions applied on the data returned by the queries to transform them before being used to create the insight. The formulas needs to be a valid mathematical expression, supported by MathJS - [https://mathjs.org/docs/expressions/syntax.html](https://mathjs.org/docs/expressions/syntax.html) A formula is created by using the query names as the variable. The formulas must contain at least one query name in the LiquidJS format \{\{query\_name}} or \{\{\['query name']}} which will be substituted with the query result. For example, if you have 2 queries, 'Was Booking Made' and 'Average Call Duration', you can create a formula like this: ``` {{['Query 1']}} / {{['Query 2']}} * 100 ``` ``` ({{[Query 1]}} * 10) + {{[Query 2]}} ``` This will take the You can also use the query names as the variable in the formula.
    - `name` (string, optional) — This is the name of the Insight.
    - `systemKey` (string, optional) — Stable server-owned identifier for system-created insights.
    - `timeRange` (InsightTimeRange, optional) — The time range used to query the text-value data.

## Types

### ReportingInsightPreviewPostRequestBodyContentApplicationJsonSchemaDiscriminatorMappingBarQueriesItems

### InsightFormula

A formula used to calculate an insight from its query results, with an optional display name.

- `formula` (string, required) — This is the formula to calculate the insight from the queries. The formula needs to be a valid mathematical expression. The formula must contain at least one query name in the LiquidJS format \{\{query\_name}} or \{\{\['query name']}} which will be substituted with the query result. Any MathJS formula is allowed - [https://mathjs.org/docs/expressions/syntax.html](https://mathjs.org/docs/expressions/syntax.html) Common valid math operations are +, -, \*, /, %
- `name` (string, optional) — This is the name of the formula. It will be used to label the formula in the insight board on the UI.

### BarInsightMetadata

Display settings for a bar insight, including chart name, axis labels, and optional y-axis bounds.

- `xAxisLabel` (string, optional) — Label displayed on the chart's x-axis.
- `yAxisLabel` (string, optional) — Label displayed on the chart's y-axis.
- `yAxisMin` (double, optional) — Minimum value displayed on the chart's y-axis.
- `yAxisMax` (double, optional) — Maximum value displayed on the chart's y-axis.
- `name` (string, optional) — Display name for the insight chart.

### InsightTimeRangeWithStep

Start, end, timezone, and aggregation step used for a time-series insight query.

- `step` (enum, optional) — This is the group by step for aggregation. If not provided, defaults to group by day.
  - Allowed values: `minute`, `hour`, `day`, `week`, `month`, `quarter`, `year`
- `start` (InsightTimeRangeWithStepStart, optional) — This is the start date for the time range. Should be a valid ISO 8601 date-time string or relative time string. If not provided, defaults to the 7 days ago. Relative time strings of the format "-\{number}\{unit}" are allowed. Valid units are: * d: days * h: hours * w: weeks * m: months * y: years
- `end` (InsightTimeRangeWithStepEnd, optional) — This is the end date for the time range. Should be a valid ISO 8601 date-time string or relative time string. If not provided, defaults to now. Relative time strings of the format "-\{number}\{unit}" are allowed. Valid units are: * d: days * h: hours * w: weeks * m: months * y: years
- `timezone` (string, optional) — This is the timezone you want to set for the query. If not provided, defaults to UTC.

### ReportingInsightPreviewPostRequestBodyContentApplicationJsonSchemaDiscriminatorMappingPieQueriesItems

### InsightTimeRange

Start, end, and timezone used to limit an insight query by time.

- `start` (InsightTimeRangeStart, optional) — This is the start date for the time range. Should be a valid ISO 8601 date-time string or relative time string. If not provided, defaults to the 7 days ago. Relative time strings of the format "-\{number}\{unit}" are allowed. Valid units are: * d: days * h: hours * w: weeks * m: months * y: years
- `end` (InsightTimeRangeEnd, optional) — This is the end date for the time range. Should be a valid ISO 8601 date-time string or relative time string. If not provided, defaults to now. Relative time strings of the format "-\{number}\{unit}" are allowed. Valid units are: * d: days * h: hours * w: weeks * m: months * y: years
- `timezone` (string, optional) — This is the timezone you want to set for the query. If not provided, defaults to UTC.

### ReportingInsightPreviewPostRequestBodyContentApplicationJsonSchemaDiscriminatorMappingLineQueriesItems

### LineInsightMetadata

Display settings for a line insight, including chart name, axis labels, and optional y-axis bounds.

- `xAxisLabel` (string, optional) — Label displayed on the chart's x-axis.
- `yAxisLabel` (string, optional) — Label displayed on the chart's y-axis.
- `yAxisMin` (double, optional) — Minimum value displayed on the chart's y-axis.
- `yAxisMax` (double, optional) — Maximum value displayed on the chart's y-axis.
- `name` (string, optional) — Display name for the insight chart.

### ReportingInsightPreviewPostRequestBodyContentApplicationJsonSchemaDiscriminatorMappingTextQueriesItems

### ReportingInsightPreviewPostRequestBodyContentApplicationJsonSchemaDiscriminatorMappingTextFormula

Formulas are mathematical expressions applied on the data returned by the queries to transform them before being used to create the insight. The formulas needs to be a valid mathematical expression, supported by MathJS - [https://mathjs.org/docs/expressions/syntax.html](https://mathjs.org/docs/expressions/syntax.html) A formula is created by using the query names as the variable. The formulas must contain at least one query name in the LiquidJS format \{\{query\_name}} or \{\{\['query name']}} which will be substituted with the query result. For example, if you have 2 queries, 'Was Booking Made' and 'Average Call Duration', you can create a formula like this: ``` {{['Query 1']}} / {{['Query 2']}} * 100 ``` ``` ({{[Query 1]}} * 10) + {{[Query 2]}} ``` This will take the You can also use the query names as the variable in the formula.

### ReportingInsightIdPatchResponsesContentApplicationJsonSchemaDiscriminatorMappingBarQueriesItems

### ReportingInsightIdPatchResponsesContentApplicationJsonSchemaDiscriminatorMappingPieQueriesItems

### ReportingInsightIdPatchResponsesContentApplicationJsonSchemaDiscriminatorMappingLineQueriesItems

### ReportingInsightIdPatchResponsesContentApplicationJsonSchemaDiscriminatorMappingTextQueriesItems

### ReportingInsightIdPatchResponsesContentApplicationJsonSchemaDiscriminatorMappingTextFormula

Formulas are mathematical expressions applied on the data returned by the queries to transform them before being used to create the insight. The formulas needs to be a valid mathematical expression, supported by MathJS - [https://mathjs.org/docs/expressions/syntax.html](https://mathjs.org/docs/expressions/syntax.html) A formula is created by using the query names as the variable. The formulas must contain at least one query name in the LiquidJS format \{\{query\_name}} or \{\{\['query name']}} which will be substituted with the query result. For example, if you have 2 queries, 'Was Booking Made' and 'Average Call Duration', you can create a formula like this: ``` {{['Query 1']}} / {{['Query 2']}} * 100 ``` ``` ({{[Query 1]}} * 10) + {{[Query 2]}} ``` This will take the You can also use the query names as the variable in the formula.

### JSONQueryOnCallTableWithStringTypeColumn

VapiQL JSON query that counts values from a string-valued call-table column with optional call filters.

- `type` (enum, required) — This is the type of query. Only allowed type is "vapiql-json".
  - Allowed values: `vapiql-json`
- `table` (enum, required) — This is the table that will be queried.
  - Allowed values: `call`
- `column` (enum, required) — This is the column that will be queried in the selected table. Available columns depend on the selected table. String Type columns are columns where the rows store String data
  - Allowed values: `id`, `artifact.structuredOutputs[OutputID]`
- `operation` (enum, required) — This is the aggregation operation to perform on the column. When the column is a string type, the operation must be "count".
  - Allowed values: `count`
- `filters` (list of JsonQueryOnCallTableWithStringTypeColumnFiltersItems, optional) — This is the filters to apply to the insight. The discriminator automatically selects the correct filter type based on column and operator.
- `name` (string, optional) — This is the name of the query. It will be used to label the query in the insight board on the UI.

### JSONQueryOnCallTableWithNumberTypeColumn

VapiQL JSON query that aggregates a numeric call-table column with optional call filters.

- `type` (enum, required) — This is the type of query. Only allowed type is "vapiql-json".
  - Allowed values: `vapiql-json`
- `table` (enum, required) — This is the table that will be queried.
  - Allowed values: `call`
- `column` (enum, required) — This is the column that will be queried in the selected table. Available columns depend on the selected table. Number Type columns are columns where the rows store Number data
  - Allowed values: `cost`, `duration`, `averageModelLatency`, `averageVoiceLatency`, `averageTranscriberLatency`, `averageTurnLatency`, `averageEndpointingLatency`, `artifact.structuredOutputs[OutputID]`
- `operation` (enum, required) — This is the aggregation operation to perform on the column. When the column is a number type, the operation must be one of the following: - average - sum - min - max
  - Allowed values: `average`, `sum`, `min`, `max`
- `filters` (list of JsonQueryOnCallTableWithNumberTypeColumnFiltersItems, optional) — This is the filters to apply to the insight. The discriminator automatically selects the correct filter type based on column and operator.
- `name` (string, optional) — This is the name of the query. It will be used to label the query in the insight board on the UI.

### JSONQueryOnCallTableWithStructuredOutputColumn

VapiQL JSON query that aggregates or counts a structured-output value stored on call records.

- `type` (enum, required) — This is the type of query. Only allowed type is "vapiql-json".
  - Allowed values: `vapiql-json`
- `table` (enum, required) — This is the table that will be queried.
  - Allowed values: `call`
- `column` (enum, required) — This is the column that will be queried in the call table. Structured Output Type columns are only to query on artifact.structuredOutputs[OutputID] column.
  - Allowed values: `artifact.structuredOutputs[OutputID]`
- `operation` (enum, required) — This is the aggregation operation to perform on the column. When the column is a structured output type, the operation depends on the value of the structured output. If the structured output is a string or boolean, the operation must be "count". If the structured output is a number, the operation can be "average", "sum", "min", or "max".
  - Allowed values: `average`, `count`, `sum`, `min`, `max`
- `filters` (list of JsonQueryOnCallTableWithStructuredOutputColumnFiltersItems, optional) — This is the filters to apply to the insight. The discriminator automatically selects the correct filter type based on column and operator.
- `name` (string, optional) — This is the name of the query. It will be used to label the query in the insight board on the UI.

### JSONQueryOnEventsTable

VapiQL JSON query that counts or calculates the percentage of matching events using optional typed event-data filters.

- `type` (enum, required) — This is the type of query. Only allowed type is "vapiql-json".
  - Allowed values: `vapiql-json`
- `table` (enum, required) — This is the table that will be queried. Must be "events" for event-based insights.
  - Allowed values: `events`
- `on` (enum, required) — The event type to query
  - Allowed values: `call.started`, `call.ended`, `call.inProgress`, `call.queued`, `call.transportConnected`, `call.transportDisconnected`, `call.transportReconnected`, `call.transferInitiated`, `call.transferCompleted`, `call.transferFailed`, `call.transferCancelled`, `call.handoffInitiated`, `call.handoffCompleted`, `call.handoffFailed`, `call.assistantSwapped`, `call.assistantStarted`, `call.customerJoined`, `call.customerLeft`, `call.controlReceived`, `call.listenStarted`, `call.recordingStarted`, `call.recordingPaused`, `call.recordingResumed`, `call.voicemailDetected`, `call.voicemailNotDetected`, `call.dtmfReceived`, `call.dtmfSent`, `call.amdDetected`, `call.hookTriggered`, `call.hookSucceeded`, `call.hookFailed`, `call.statusReceived`, `call.silenceTimeout`, `call.microphoneTimeout`, `call.maxDurationReached`, `assistant.voice.requestStarted`, `assistant.voice.requestSucceeded`, `assistant.voice.requestFailed`, `assistant.voice.connectionOpened`, `assistant.voice.connectionClosed`, `assistant.voice.firstAudioReceived`, `assistant.voice.audioChunkReceived`, `assistant.voice.generationSucceeded`, `assistant.voice.generationFailed`, `assistant.voice.textPushed`, `assistant.voice.reconnecting`, `assistant.voice.cleanup`, `assistant.voice.clearing`, `assistant.voice.voiceSwitched`, `assistant.model.requestStarted`, `assistant.model.requestSucceeded`, `assistant.model.requestFailed`, `assistant.model.requestAttemptStarted`, `assistant.model.requestAttemptSucceeded`, `assistant.model.requestAttemptFailed`, `assistant.knowledgeBase.requestSucceeded`, `assistant.model.connectionOpened`, `assistant.model.connectionClosed`, `assistant.model.firstTokenReceived`, `assistant.model.tokenReceived`, `assistant.model.responseSucceeded`, `assistant.model.responseFailed`, `assistant.model.responseEmpty`, `assistant.model.toolCallsReceived`, `assistant.model.reconnecting`, `assistant.model.cleanup`, `assistant.model.clearing`, `assistant.tool.started`, `assistant.tool.completed`, `assistant.tool.failed`, `assistant.tool.delayedMessageSent`, `assistant.tool.timeout`, `assistant.tool.asyncCallbackReceived`, `assistant.transcriber.requestStarted`, `assistant.transcriber.requestSucceeded`, `assistant.transcriber.requestFailed`, `assistant.transcriber.connectionOpened`, `assistant.transcriber.connectionClosed`, `assistant.transcriber.partialTranscript`, `assistant.transcriber.finalTranscript`, `assistant.transcriber.keepAlive`, `assistant.transcriber.reconnecting`, `assistant.transcriber.cleanup`, `assistant.transcriber.clearing`, `assistant.transcriber.transcriptIgnored`, `assistant.transcriber.languageSwitched`, `assistant.analysis.structuredOutputRequest`, `assistant.analysis.structuredOutputResponse`, `assistant.analysis.structuredOutputError`, `assistant.analysis.structuredOutputGenerated`, `assistant.analysis.structuredOutputSkipped`, `pipeline.turnStarted`, `pipeline.cleared`, `pipeline.botSpeechStarted`, `pipeline.botSpeechStopped`, `pipeline.userSpeechStarted`, `pipeline.userSpeechStopped`, `pipeline.endpointingTriggered`, `pipeline.firstMessageStarted`, `pipeline.firstMessageCompleted`
- `operation` (enum, required) — This is the operation to perform on matching events. - "count": Returns the raw count of matching events - "percentage": Returns (count of matching events / total calls) * 100
  - Allowed values: `count`, `percentage`
- `filters` (list of JsonQueryOnEventsTableFiltersItems, optional) — These are the filters to apply to the events query. Each filter filters on a field specific to the event type.
- `name` (string, optional) — This is the name of the query. It will be used to label the query in the insight board on the UI.

### InsightTimeRangeWithStepStart

This is the start date for the time range. Should be a valid ISO 8601 date-time string or relative time string. If not provided, defaults to the 7 days ago. Relative time strings of the format "-\{number}\{unit}" are allowed. Valid units are: * d: days * h: hours * w: weeks * m: months * y: years

### InsightTimeRangeWithStepEnd

This is the end date for the time range. Should be a valid ISO 8601 date-time string or relative time string. If not provided, defaults to now. Relative time strings of the format "-\{number}\{unit}" are allowed. Valid units are: * d: days * h: hours * w: weeks * m: months * y: years

### InsightTimeRangeStart

This is the start date for the time range. Should be a valid ISO 8601 date-time string or relative time string. If not provided, defaults to the 7 days ago. Relative time strings of the format "-\{number}\{unit}" are allowed. Valid units are: * d: days * h: hours * w: weeks * m: months * y: years

### InsightTimeRangeEnd

This is the end date for the time range. Should be a valid ISO 8601 date-time string or relative time string. If not provided, defaults to now. Relative time strings of the format "-\{number}\{unit}" are allowed. Valid units are: * d: days * h: hours * w: weeks * m: months * y: years

### JsonQueryOnCallTableWithStringTypeColumnFiltersItems

### JsonQueryOnCallTableWithNumberTypeColumnFiltersItems

### JsonQueryOnCallTableWithStructuredOutputColumnFiltersItems

### JsonQueryOnEventsTableFiltersItems

### FilterStringTypeColumnOnCallTable

Filters call records by comparing or searching a string-valued field.

- `column` (enum, required) — This is the column in the call table that will be filtered on. String Type columns are columns where the rows store data as a string. Must be a valid column for the selected table.
  - Allowed values: `assistantId`, `workflowId`, `squadId`, `phoneNumberId`, `type`, `customerNumber`, `status`, `endedReason`, `forwardedPhoneNumber`, `campaignId`
- `operator` (enum, required) — This is the operator to use for the filter. For string type columns, the operator must be "=", "!=", "contains", "not contains"
  - Allowed values: `=`, `!=`, `contains`, `not_contains`
- `value` (string, required) — This is the value to filter on.

### FilterStringArrayTypeColumnOnCallTable

Filters string-valued call fields using a list of values or an emptiness test.

- `column` (enum, required) — This is the column in the call table that will be filtered on. String Array Type columns are the same as String Type columns, but provides the ability to filter on multiple values provided as an array. Must be a valid column for the selected table.
  - Allowed values: `assistantId`, `workflowId`, `squadId`, `phoneNumberId`, `type`, `customerNumber`, `status`, `endedReason`, `forwardedPhoneNumber`, `campaignId`
- `operator` (enum, required) — This is the operator to use for the filter. The operator must be `in` or `not_in`.
  - Allowed values: `in`, `not_in`, `is_empty`, `is_not_empty`
- `value` (list of string, required) — These are the values to filter on.

### FilterNumberTypeColumnOnCallTable

Filters call records by comparing a numeric field with a value.

- `column` (enum, required) — This is the column in the call table that will be filtered on. Number Type columns are columns where the rows store data as a number. Must be a valid column for the selected table.
  - Allowed values: `duration`, `cost`, `averageModelLatency`, `averageVoiceLatency`, `averageTranscriberLatency`, `averageTurnLatency`, `averageEndpointingLatency`
- `operator` (enum, required) — This is the operator to use for the filter. For number type columns, the operator must be "=", ">", "\<", ">=", "\<="
  - Allowed values: `=`, `!=`, `>`, `<`, `>=`, `<=`
- `value` (double, required) — This is the value to filter on.

### FilterNumberArrayTypeColumnOnCallTable

Filters numeric call fields using a list of values or an emptiness test.

- `column` (enum, required) — This is the column in the call table that will be filtered on. Number Array Type columns are the same as Number Type columns, but provides the ability to filter on multiple values provided as an array. Must be a valid column for the selected table.
  - Allowed values: `duration`, `cost`, `averageModelLatency`, `averageVoiceLatency`, `averageTranscriberLatency`, `averageTurnLatency`, `averageEndpointingLatency`
- `operator` (enum, required) — This is the operator to use for the filter. The operator must be `in` or `not_in`.
  - Allowed values: `in`, `not_in`, `is_empty`, `is_not_empty`
- `value` (list of double, required) — This is the value to filter on.

### FilterDateTypeColumnOnCallTable

Filters call records by comparing a start or end timestamp with a date.

- `column` (enum, required) — This is the column in the call table that will be filtered on. Date Type columns are columns where the rows store data as a date. Must be a valid column for the selected table.
  - Allowed values: `startedAt`, `endedAt`
- `operator` (enum, required) — This is the operator to use for the filter. For date type columns, the operator must be "=", ">", "\<", ">=", "\<="
  - Allowed values: `=`, `!=`, `>`, `<`, `>=`, `<=`
- `value` (string, required) — This is the value to filter on. Must be a valid ISO 8601 date-time string.

### FilterStructuredOutputColumnOnCallTable

Filters a structured-output value stored on a call using comparison, membership, containment, or emptiness operators.

- `column` (enum, required) — This is the column in the call table that will be filtered on. Structured Output Type columns are only to filter on artifact.structuredOutputs[OutputID] column.
  - Allowed values: `artifact.structuredOutputs[OutputID]`
- `operator` (enum, required) — This is the operator to use for the filter. The operator depends on the value type of the structured output. If the structured output is a string or boolean, the operator must be "=", "!=" If the structured output is a number, the operator must be "=", ">", "\<", ">=", "\<=" If the structured output is an array, the operator must be "in" or "not\_in"
  - Allowed values: `=`, `!=`, `>`, `<`, `>=`, `<=`, `in`, `not_in`, `contains`, `not_contains`, `is_empty`, `is_not_empty`
- `value` (FilterStructuredOutputColumnOnCallTableValue, required) — This is the value to filter on. The value type depends on the structured output type being filtered.

### EventsTableStringCondition

Filters event data by comparing or searching a string field.

- `column` (string, required) — The string field name from the event data
- `operator` (enum, required) — String comparison operator
  - Allowed values: `=`, `!=`, `contains`, `notContains`
- `value` (string, required) — The string value to compare

### EventsTableNumberCondition

Filters event data by comparing a numeric field with a value.

- `column` (string, required) — The number field name from the event data
- `operator` (enum, required) — Number comparison operator
  - Allowed values: `=`, `!=`, `>`, `>=`, `<`, `<=`
- `value` (double, required) — The number value to compare

### EventsTableBooleanCondition

Filters event data by comparing a boolean field with an expected value.

- `column` (string, required) — The boolean field name from the event data
- `operator` (enum, required) — Boolean comparison operator
  - Allowed values: `=`
- `value` (boolean, required) — The boolean value to compare

### FilterStructuredOutputColumnOnCallTableValue

This is the value to filter on. The value type depends on the structured output type being filtered.

## Examples

**Request**

```json
{
  "type": "bar",
  "queries": [
    {
      "column": "id",
      "operation": "count",
      "table": "call",
      "type": "vapiql-json"
    }
  ]
}
```

**Response**

```json
{
  "type": "bar",
  "createdAt": "2024-01-15T09:30:00Z",
  "id": "string",
  "orgId": "string",
  "queries": [
    {
      "column": "id",
      "filters": [
        {
          "column": "assistantId",
          "operator": "=",
          "value": "string"
        }
      ],
      "name": "Total Calls",
      "operation": "count",
      "table": "call",
      "type": "vapiql-json"
    }
  ],
  "updatedAt": "2024-01-15T09:30:00Z",
  "formulas": [
    {
      "formula": "string",
      "name": "Booking Rate"
    }
  ],
  "groupBy": "assistantId",
  "metadata": {
    "xAxisLabel": "string",
    "yAxisLabel": "string",
    "yAxisMin": 1.1,
    "yAxisMax": 1.1,
    "name": "string"
  },
  "name": "string",
  "systemKey": "string",
  "timeRange": {
    "step": "minute",
    "start": "\"2025-01-01\" or \"-7d\" or \"now\"",
    "end": "\"2025-01-01\" or \"now\"",
    "timezone": "string"
  }
}
```

**SDK Code**

```python
from vapi import Vapi, JsonQueryOnCallTableWithStringTypeColumn
from vapi.insight import InsightControllerCreateRequest_Bar

client = Vapi(
    token="YOUR_TOKEN_HERE",
)

client.insight.insight_controller_create(
    request=InsightControllerCreateRequest_Bar(
        queries=[
            JsonQueryOnCallTableWithStringTypeColumn(
                type="vapiql-json",
                table="call",
                column="id",
                operation="count",
            )
        ],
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
    request := &serversdkgo.InsightControllerCreateRequest{
        Bar: &serversdkgo.CreateBarInsightFromCallTableDto{
            Queries: []*serversdkgo.CreateBarInsightFromCallTableDtoQueriesItem{
                &serversdkgo.CreateBarInsightFromCallTableDtoQueriesItem{
                    JsonQueryOnCallTableWithStringTypeColumn: &serversdkgo.JsonQueryOnCallTableWithStringTypeColumn{
                        Column: serversdkgo.JsonQueryOnCallTableWithStringTypeColumnColumnId,
                        Operation: serversdkgo.JsonQueryOnCallTableWithStringTypeColumnOperationCount,
                        Table: serversdkgo.JsonQueryOnCallTableWithStringTypeColumnTableCall,
                        Type: serversdkgo.JsonQueryOnCallTableWithStringTypeColumnTypeVapiqlJson,
                    },
                },
            },
        },
    }
    client.Insight.InsightControllerCreate(
        context.TODO(),
        request,
    )
}

```
