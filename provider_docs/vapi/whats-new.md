<!-- source: https://docs.vapi.ai/whats-new.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# What's New?

#### Subscribe to the latest product updates

<form method="POST" action="https://customerioforms.com/forms/submit_action?site_id=5f95a74ff6539f0bc48f&form_id=01jk7tf2khhf5satn62531qe25&success_url=https://docs.vapi.ai/whats-new">
  E-mail address

  <input id="email_input" type="email" name="email" placeholder="Enter your email" required />

  Submit

   
</form>

## September 28, 2026

# What's New: Week of September 28, 2026

1. **Composer Per-Conversation Approval Modes**: [Composer](/composer) now lets you choose when each conversation pauses for approval: ask before all changes, allow creates but ask before updates, deletes, runs, or publishing, bypass approvals entirely, or set custom permissions by resource and action.

2. **Eval Run History**: You can now browse your complete [Eval run history](/observability/evals-quickstart#view-run-history) with search and pagination, and share a specific run result by URL.

3. **Fixes and Improvements**:
   * **Call logs**: The logs table now shows clearer, deterministic error messages for 4xx responses instead of retrying unnecessarily, and the date picker now lets you select the full retention window.
   * **Voice fallback**: xAI terminal voice failures raised before a call starts are now delivered, the fallback voice no longer greets out of turn, and replacing a voice no longer consumes a second fallback.

## September 21, 2026

# What's New: Week of September 21, 2026

1. **Faster OpenAI Responses with Service Tiers**: You can now set `serviceTier` to `fast` on your OpenAI [GPT-5.6 and GPT-5.5 models](/providers/model/openai#service-tier) to request OpenAI's faster processing tier for latency-sensitive calls.

2. **Provider Request IDs for Bring Your Own Key (BYOK)**: For [BYOK](/customization/provider-keys) models, call logs now include the provider's request ID for your language model, transcriber, and voice providers, so you can share it with the provider when getting support.

## September 14, 2026

# What's New: Week of September 14, 2026

1. **Anthropic Bedrock Fallback Models**: You can now set a same-provider fallback model for [Anthropic Bedrock](/providers/model/anthropic-bedrock) in the assistant editor.

2. **Simulations in Composer**: [Composer](/composer) can now create and run [simulations](/observability/simulations-overview) for you, including scenarios, tester personalities, and suites, so you can test your assistant right from the conversation.

## September 7, 2026

# What's New: Week of September 7, 2026

1. **Chat Tests Your Draft**: In the assistant editor, Chat now runs your current unsaved configuration instead of the published version, so you can test your edits before publishing.

2. **Duplicate Simulation Suites**: You can now duplicate an existing [simulation suite](/observability/simulations-overview).

3. **Model Retirement Notices**: You now receive an email the day before a model your assistant uses is retired.

## August 31, 2026

# What's New: Week of August 31, 2026

1. **Campaigns**: You can now create and run outbound [calling campaigns](/outbound-campaigns/overview) from the dashboard. Upload your contacts, pick an assistant, and track results as calls complete.

2. **Prompt Editor**: The assistant editor now includes a prompt editor where you can generate a prompt from a short description, insert variables, and search within your prompt.

3. **Soniox Endpoint Controls**: You can now tune the [Soniox transcriber's](/providers/transcriber/soniox) endpoint sensitivity and endpoint latency adjustment level for finer control over turn taking.

4. **Named Transfer Destinations**: You can now give each [transfer destination](/calls/call-dynamic-transfers) a friendly name that shows in your call logs instead of a raw phone number.

5. **Auto-Start Video Recording**: For web calls with [video recording](/assistants/call-recording) enabled, the recording now starts automatically when the caller joins, so your video recordings are captured reliably. This requires upgrading to the latest web SDK version.

## August 24, 2026

# What's New: Week of August 24, 2026

1. **AssemblyAI Universal 3.5 Pro**: AssemblyAI's [Universal 3.5 Pro](/providers/transcriber/assembly-ai) model is now available as a transcriber for your assistants.

2. **Websocket Call Type Filter**: You can now filter call logs by Websocket call type.

## August 17, 2026

# What's New: Week of August 17, 2026

1. **Assistant and Tool Versioning**: Edits no longer go live immediately. Work in a draft, publish when you're ready, and every publish creates a named [version snapshot](/assistants/versioning), so you can go back to your history to see what changed or roll back to a previous version as needed. You can also pin a specific tool version to an assistant.

2. **Call Artifact Upload Webhook**: A new [`call.artifact.upload`](/api-reference/webhooks/server-message) server message fires as each recording, packet capture, and log finishes uploading, and it includes the result for each, so you can process artifacts as they arrive instead of waiting for the end of call report.

3. **Azure Region Pinning for GPT-5 Models**: You can now pin a GPT-5 model to a specific [Azure](/providers/model/azure-openai) region by adding the region to the model name after a colon (for example `gpt-5:eastus2`), which keeps requests in that region for lower latency and data residency. It uses Vapi's platform Azure credential, so no Bring Your Own Key (BYOK) is needed.

## August 10, 2026

# What's New: Week of August 10, 2026

1. **Simulations**: You can now build [simulation](/observability/simulations-overview) suites and run them against your assistants or squads to test and evaluate their behavior, with detailed results for each run.

2. **Unified Provider and Model Picker**: The assistant editor now combines provider and model into a single picker for your LLM, voice, and transcriber.

3. **Chat and Session Log Export**: You can now export selected rows from chat and session logs and use a bulk-actions bar, matching the call logs experience.

4. **SIP Transfer Improvements**: Blind [call transfers](/call-forwarding) now support a configurable `fallbackPlan`, SIP verb, and dial timeout, and cold-transfer outcomes now appear in call logs.

5. **Composer Improvements**: [Composer](/composer) is now more capable, reliable, and easier to use when building voice agents.
   * Upload files for it to reference, read current Vapi documentation directly, and follow new Vapi-built skills for building assistants, choosing models, managing tools, configuring phone numbers, and debugging calls.
   * Longer, multi-step tasks are far more reliable, with mid-task error recovery and progress that survives page refreshes and thread switches.
   * Connect Google Calendar from the conversation, clickable resource mentions with copyable IDs, and cleaner, collapsible activity timelines.

## August 3, 2026

# What's New: Week of August 3, 2026

1. **Conditional Structured Outputs**: You can now add conditions to a [structured output](/assistants/structured-outputs) so it only generates when the condition is met, and any skipped outputs are surfaced in the assistant preview, call logs, and sessions.

2. **Deepgram Aura-2 German Voices**: New German voices are now available for [Deepgram's Aura-2](/providers/voice/deepgram) voice.

## July 27, 2026

# What's New: Week of July 27, 2026

## New Models

1. **Anthropic Claude Sonnet 5**: Anthropic's Claude Sonnet 5 is now available as a model for assistants.

2. **OpenAI GPT-5.5 "Instant"**: OpenAI's [GPT-5.5](/providers/model/openai) (`gpt-5.5` and `chat-latest`) is now available as a model for assistants.

3. **OpenAI GPT-5.6 Models**: OpenAI's [GPT-5.6](/providers/model/openai) models (`sol`, `terra`, and `luna`) are now available for assistants.

4. **Inworld TTS-2**: Inworld's [TTS-2](/providers/voice/inworld) voice is now available for assistants.

## SIP Call Transfers

1. **SIP Warm Transfer Audio**: Warm [call transfers](/call-forwarding) on SIP calls now play hold audio to the operator and a completion sound (`transferCompleteAudioUrl`) when the transfer connects.

## July 20, 2026

# What's New: Week of July 20, 2026

1. **Model Intelligence**: You can now set your assistant's transcriber, llm, and voice models in one click with a [Model Preset](/assistants/model-intelligence/presets) (choose between Balanced, High Intelligence, Ultra Fast, or Cost Saver), and see the latency, cost, and quality metrics for your chosen models so you can compare options and optimize with data.

2. **Recording Download URLs in the End of Call Report**: The end of call report now includes short-lived presigned download URLs for your [call recordings and logs](/assistants/retrieve-call-artifacts), so you can download them directly.

3. **End of Call Reports with Zero Data Retention**: End of call reports are now reliably delivered for transient assistants running under Zero Data Retention.

## July 13, 2026

# What's New: Week of July 13, 2026

1. **Playback Speed for Recordings**: Call recording players now include a playback-speed control.

2. **Download Every Recording Type**: You can now download every recording a call produced: mono, stereo, separate assistant and customer tracks, video, and packet capture.

3. **VAD Transitions in Call Logs**: The call log now surfaces voice-activity-detection transitions with a per-phase latency breakdown.

4. **HIPAA Compliance**: xAI is now HIPAA-compliant across its model, voice, and transcriber.

## June 29, 2026

# What's New: Week of June 29, 2026

1. **OpenAI Realtime v2**: OpenAI's latest [Realtime v2](https://docs.vapi.ai/openai-realtime) model is now available for assistants.

2. **AI-Generated Tool Failure and Completion Messages**: You can now set `role: 'system'` on request-failed [tool messages](https://docs.vapi.ai/tools/custom-tools), and the dashboard has a new UI for configuring AI-generated messages when tools fail or complete. This gives assistants more natural responses when tools hit errors.

3. **Call Logs Improvements**:
   * Significant latency improvements across both the dashboard and the `/calls` API endpoints.
   * The call detail flyout now shows which assistant or squad handled the call, includes a link to the assistant or squad, and indicates which phone number was used.
   * In squad or handoff calls, transcript messages now show which assistant said what, making it easier to trace conversation flow.

4. **MCP Child Tools in Dashboard**: When you connect an [MCP server](https://docs.vapi.ai/sdk/mcp-server), the dashboard tool form now lists all child tools it discovers, so you can see exactly what capabilities your MCP server exposes.

## June 22, 2026

# What's New: Week of June 22, 2026

1. **Gemini 3.5 Flash and 3.1 Flash-Lite**: Google's [Gemini 3.5 Flash and 3.1 Flash-Lite](https://docs.vapi.ai/providers/model/gemini) models are now available for assistants.

2. **Soniox stt-rt-v5**: A new `stt-rt-v5` real-time speech-to-text model is available for the Soniox transcriber.

3. **Discord Login Removed**: Discord is no longer offered as a login or signup option.

4. **Variable Values in Handoff Webhooks**: After an assistant handoff, webhook payloads now include the assistant's configured `variableValues`.

## June 15, 2026

# What's New: Week of June 15, 2026

1. **Claude Haiku (Global)**: Now available as a model through [Amazon Bedrock](https://docs.vapi.ai/providers/model/anthropic-bedrock) for assistants.

2. **Pronunciation Dictionary Management in Voice Config**: [Pronunciation dictionaries](https://docs.vapi.ai/assistants/pronunciation-dictionaries) configured via the API can now be viewed and managed directly in an assistant's voice settings in the dashboard.
   * Stale dictionary references are flagged when a voice changes to a model that cannot apply them.

3. **Rotating Tool Messages**: You can now configure multiple [message variants](https://docs.vapi.ai/tools/custom-tools) for a tool, and the assistant picks one at random so longer calls feel less repetitive.

4. **Dynamic Variables in Test Calls**: A dialog lets you set [dynamic variable](https://docs.vapi.ai/assistants/dynamic-variables) values before starting a test call from the dashboard.

5. **Concurrency and Rate Limits in Organization Settings**: Your [call concurrency](https://docs.vapi.ai/calls/call-concurrency) cap and API request rate limit now appear as read-only fields in Organization Settings.

6. **Fixes and Improvements**:
   * Cartesia voice overrides in squads now apply correctly instead of falling back to a hard-coded default.
   * Duplicate tools sharing the same `function.name` are de-duplicated during model streaming, preventing duplicate tool calls.
   * The call concurrency chart in analytics now renders correctly.

## June 1, 2026

# What's New: Week of June 1, 2026

1. **xAI Speech-to-Text and Text-to-Speech**: xAI is now available as a transcriber (STT) and voice (TTS) provider for assistants.

2. **Upgraded Vapi Voices**: A new text-to-speech model powering [Vapi Voices](https://docs.vapi.ai/providers/voice/vapi-voices) makes them sound more authentic, human, and consistent — at \~50% lower cost.
   * Existing deployments don't change automatically — opt in by setting `version: 2` on the voice configuration via the API or Dashboard. See [Vapi Voices](https://docs.vapi.ai/providers/voice/vapi-voices) for supported voices and audio samples.

3. **Pronunciation Dictionaries in the Dashboard**: The Assistants view now supports creating new [pronunciation dictionaries](https://docs.vapi.ai/assistants/pronunciation-dictionaries) directly from the dashboard.

4. **Phone Number Fixes**: Improvements to phone number creation and listing.
   * The Phone Numbers list no longer breaks on rows with no number or SIP URI.
   * Creating a phone number now validates its Vapi identifier up front.

## May 25, 2026

# What's New: Week of May 25, 2026

1. **Dashboard Performance**: Front-end infrastructure improvements for faster page loads and a snappier feel across the dashboard.

## May 18, 2026

# What's New: Week of May 18, 2026

1. **Responsive UI Polish**: A round of UI adjustments to make the app work better across viewport sizes.

2. **New Composer-Based Onboarding Flow**: A new onboarding experience built on top of the Assistant Builder and powered by Composer is rolling out to select users as part of a phased release.

## May 11, 2026

# What's New: Week of May 11, 2026

1. **New Assistant Builder Experience**: An updated, streamlined assistant configuration experience, now available to all users.
   * UI optimizations for the Phone Numbers page were also made to align its look and interactions with the new experience.

## May 4, 2026

# What's New: Week of May 4, 2026

1. **Soniox — General Availability**: The Soniox transcriber is now rolled out to all customers. Configure it on any assistant via `assistant.transcriber` (provider: `soniox`) for low-latency, multilingual real-time speech-to-text.

_Showing the 20 most recent of 178 entries. Append `/llms.txt` to the changelog URL for the complete index._
