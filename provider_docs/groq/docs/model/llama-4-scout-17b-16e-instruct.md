<!-- source: https://console.groq.com/docs/model/llama-4-scout-17b-16e-instruct -->

[![Groq](/groq-logo.svg)](/home)

[Docs](/docs/overview)[Login](/home)

[Playground](/playground)

[API Keys](/keys)

[Dashboard](/dashboard)

[Docs](/docs)

[Log In](/login)

Documentation
-------------

[Docs](/docs/overview)[API Reference](/docs/api-reference)

Search

Docs
----

### Getting Started

[Overview](/docs/overview)[Quickstart](/docs/quickstart)[Models](/docs/models)[OpenAI Compatibility](/docs/openai)[Responses API](/docs/responses-api)[Rate Limits](/docs/rate-limits)[Templates](/docs/examples)[API Reference](/docs/api-reference)

### Core Features

[Text Generation](/docs/text-chat)[Speech to Text](/docs/speech-to-text)[Text to Speech](/docs/text-to-speech)[Orpheus](/docs/text-to-speech/orpheus)[OCR and Image Recognition](/docs/vision)[Reasoning](/docs/reasoning)[Content Moderation](/docs/content-moderation)[Structured Outputs](/docs/structured-outputs)[Prompt Caching](/docs/prompt-caching)

### Tools & Integrations

[Tool Use](/docs/tool-use/overview)[Overview](/docs/tool-use/overview)[Groq Built-In Tools](/docs/tool-use/built-in-tools)[Code Execution](/docs/tool-use/built-in-tools/code-execution)[Browser Search (GPT OSS Models)](/docs/tool-use/built-in-tools/browser-search)[Remote Tools and MCP](/docs/tool-use/remote-mcp)[Connectors](/docs/tool-use/remote-mcp/connectors)[Local Tool Calling](/docs/tool-use/local-tool-calling)[Integrations Catalog](/docs/integrations)[Coding with Groq](/docs/coding-with-groq)[Factory Droid](/docs/coding-with-groq/factory-droid)[OpenCode](/docs/coding-with-groq/opencode)[Kilo Code](/docs/coding-with-groq/kilo-code)[Roo Code](/docs/coding-with-groq/roo-code)[Cline](/docs/coding-with-groq/cline)

### Guides

[Prompting Guide](/docs/prompting)[Basics](/docs/prompting)[Patterns](/docs/prompting/patterns)[Model Migration](/docs/prompting/model-migration)[Assistant Message Prefilling](/docs/prefilling)

### Service Tiers

[Service Tiers](/docs/service-tiers)[Performance Tier](/docs/performance-tier)[Flex Processing](/docs/flex-processing)[Batch Processing](/docs/batch)

### Advanced

[LoRA Inference](/docs/lora)

### Production Readiness

[Production Checklist](/docs/production-readiness/production-ready-checklist)[Optimizing Latency](/docs/production-readiness/optimizing-latency)[Security Onboarding](/docs/production-readiness/security-onboarding)[Prometheus Metrics](/docs/prometheus-metrics)

### Account and Console

[Spend Limits](/docs/spend-limits)[Projects](/docs/projects)[Model Permissions](/docs/model-permissions)[Billing FAQs](/docs/billing-faqs)[Your Data](/docs/your-data)

### Developer Resources

[SDK Libraries](/docs/libraries)[Groq Badge](/docs/badge)[Developer Community](https://community.groq.com)[OpenBench](https://openbench.dev)[Error Codes](/docs/errors)[Changelog](/docs/changelog)

### Legal

[Policies & Notices](/docs/legal)

### Uncategorized

Search

[Docs](/docs/overview)[API Reference](/docs/api-reference)

### Getting Started

[Overview](/docs/overview)

[Quickstart](/docs/quickstart)

[Models](/docs/models)

[OpenAI Compatibility](/docs/openai)

[Responses API](/docs/responses-api)

[Rate Limits](/docs/rate-limits)

[Templates](/docs/examples)

[API Reference](/docs/api-reference)

### Core Features

[Text Generation](/docs/text-chat)

[Speech to Text](/docs/speech-to-text)

[Text to Speech](/docs/text-to-speech)

[Orpheus](/docs/text-to-speech/orpheus)

[OCR and Image Recognition](/docs/vision)

[Reasoning](/docs/reasoning)

[Content Moderation](/docs/content-moderation)

[Structured Outputs](/docs/structured-outputs)

[Prompt Caching](/docs/prompt-caching)

### Tools & Integrations

[Tool Use](/docs/tool-use/overview)

[Overview](/docs/tool-use/overview)

[Groq Built-In Tools](/docs/tool-use/built-in-tools)

[Code Execution](/docs/tool-use/built-in-tools/code-execution)

[Browser Search (GPT OSS Models)](/docs/tool-use/built-in-tools/browser-search)

[Remote Tools and MCP](/docs/tool-use/remote-mcp)

[Connectors](/docs/tool-use/remote-mcp/connectors)

[Local Tool Calling](/docs/tool-use/local-tool-calling)

[Integrations Catalog](/docs/integrations)

[Coding with Groq](/docs/coding-with-groq)

[Factory Droid](/docs/coding-with-groq/factory-droid)

[OpenCode](/docs/coding-with-groq/opencode)

[Kilo Code](/docs/coding-with-groq/kilo-code)

[Roo Code](/docs/coding-with-groq/roo-code)

[Cline](/docs/coding-with-groq/cline)

### Guides

[Prompting Guide](/docs/prompting)

[Basics](/docs/prompting)

[Patterns](/docs/prompting/patterns)

[Model Migration](/docs/prompting/model-migration)

[Assistant Message Prefilling](/docs/prefilling)

### Service Tiers

[Service Tiers](/docs/service-tiers)

[Performance Tier](/docs/performance-tier)

[Flex Processing](/docs/flex-processing)

[Batch Processing](/docs/batch)

### Advanced

[LoRA Inference](/docs/lora)

### Production Readiness

[Production Checklist](/docs/production-readiness/production-ready-checklist)

[Optimizing Latency](/docs/production-readiness/optimizing-latency)

[Security Onboarding](/docs/production-readiness/security-onboarding)

[Prometheus Metrics](/docs/prometheus-metrics)

### Account and Console

[Spend Limits](/docs/spend-limits)

[Projects](/docs/projects)

[Model Permissions](/docs/model-permissions)

[Billing FAQs](/docs/billing-faqs)

[Your Data](/docs/your-data)

### Developer Resources

[SDK Libraries](/docs/libraries)

[Groq Badge](/docs/badge)

[Developer Community](https://community.groq.com)

[OpenBench](https://openbench.dev)

[Error Codes](/docs/errors)

[Changelog](/docs/changelog)

### Legal

[Policies & Notices](/docs/legal)

Loading model information...

### [Key Technical Specifications](#key-technical-specifications)

### Model Architecture

Llama 4 Scout features an auto-regressive language model that uses a mixture-of-experts (MoE) architecture with 17B activated parameters (109B total) and incorporates early fusion for native multimodality. The model uses 16 experts to efficiently handle both text and image inputs while maintaining high performance across chat, knowledge, and code generation tasks, with a knowledge cutoff of August 2024.

### Performance Metrics

The Llama 4 Scout instruction-tuned model demonstrates exceptional performance across multiple benchmarks:

* MMLU Pro: 52.2
* ChartQA: 88.8
* DocVQA: 94.4 anls

### Use Cases

Multimodal Assistant Applications

Build conversational AI assistants that can reason about both text and images, enabling visual recognition, image reasoning, captioning, and answering questions about visual content.

Code Generation and Technical Tasks

Create AI tools for code generation, debugging, and technical problem-solving with high-quality multilingual support.

Long-Context Applications

Leverage the 128K token context window for applications requiring extensive memory, document analysis, and maintaining conversation history.

### Best Practices

* Use system prompts to improve steerability and reduce false refusals. The model is designed to be highly steerable with appropriate system prompts.
* Consider implementing system-level protections like Llama Guard for input filtering and response validation.
* For multimodal applications, this model supports up to 5 image inputs
* Deploy with appropriate safeguards when working in specialized domains or with critical content.

### [Quick Start](#quick-start)

Experience the capabilities of `meta-llama/llama-4-scout-17b-16e-instruct` on Groq:

curlJavaScriptPythonJSON

shell

```
pip install groq
```

Python

```
from groq import Groq
client = Groq()
completion = client.chat.completions.create(
    model="meta-llama/llama-4-scout-17b-16e-instruct",
    messages=[
        {
            "role": "user",
            "content": "Explain why fast inference is critical for reasoning models"
        }
    ]
)
print(completion.choices[0].message.content)
```

### Was this page helpful?

YesNoSuggest Edits
