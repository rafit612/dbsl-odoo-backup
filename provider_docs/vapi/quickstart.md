<!-- source: https://docs.vapi.ai/quickstart.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Core Models

> Understand Vapi's three core components, the transcriber, model, and voice, and how Vapi orchestrates them into a low-latency, human-sounding conversation.

At it's core, Vapi is an orchestration layer over three modules: the **transcriber**, the **model**, and the **voice**.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/1cea4d1eb082394533cb1df548d411b982b730c4f915f2fcc4de2df07c16797a/static/images/quickstart/quickstart-banner.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095307Z&X-Amz-Expires=604800&X-Amz-Signature=34333e896eeb583edaa3cb0891e200547e6fca118f13a0f68468648d510715bb&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

These three modules can be swapped out with **any provider** of your choosing; OpenAI, Groq, Deepgram, ElevenLabs, PlayHT, etc. You can even plug in your server to act as the LLM.

Vapi takes these three modules, optimizes the latency, manages the scaling & streaming, and orchestrates the conversation flow to make it sound human.

#### Listen (intake raw audio)

When a person speaks, the client device (whether it is a laptop, phone,
etc) will record raw audio (1’s & 0’s at the core of it).

This raw audio will have to either be transcribed on the client device
itself, or get shipped off to a server somewhere to turn into
transcription text.

#### Run an LLM

That transcript text will then get fed into a prompt & run through an LLM
([LLM inference](/glossary#inference)). The LLM is the core intelligence
that simulates a person behind-the-scenes.

#### Speak (text → raw audio)

The LLM outputs text that now must be spoken. That text is turned back
into raw audio (again, 1’s & 0’s), that is playable back at the user’s
device.

This process can also either happen on the user’s device itself, or on a
server somewhere (then the raw speech audio be shipped back to the user).

> **Info**
>
> The idea is to perform each phase in realtime (sensitive down to 50-100ms level), streaming between every layer. Ideally the whole flow [voice-to-voice](/glossary#voice-to-voice) clocks in at \<500-700ms.

Vapi pulls all these pieces together, ensuring a smooth & responsive conversation (in addition to providing you with a simple set of tools to manage these inner-workings).
