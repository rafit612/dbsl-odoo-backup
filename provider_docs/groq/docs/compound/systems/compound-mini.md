<!-- source: https://console.groq.com/docs/compound/systems/compound-mini -->

---
description: Overview, technical specs, use cases, and best practices for the compound mini agentic tool system on Groq.
title: Compound Mini - GroqDocs
image: https://console.groq.com/og_cloudv5.jpg
---

Decommissioned: Compound Mini was decommissioned on September 21, 2026\. Requests to groq/compound-mini are no longer supported.

Loading model information...

### [Key Technical Specifications](#key-technical-specifications)

### Model Architecture

Compound mini is powered by [Llama 3.3 70B](https://console.groq.com/docs/model/llama-3.3-70b-versatile) and [GPT-OSS 120B](https://console.groq.com/docs/model/openai/gpt-oss-120b) for intelligent reasoning and tool use. Unlike [groq/compound](https://console.groq.com/docs/compound/systems/compound), it can only use one tool per request, but has an average of 3x lower latency.

### Performance Metrics

Groq developed a new evaluation benchmark for measuring search capabilities called [RealtimeEval](https://github.com/groq/realtime-eval). This benchmark is designed to evaluate tool-using systems on current events and live data. On the benchmark, Compound Mini outperformed GPT-4o-search-preview and GPT-4o-mini-search-preview significantly.

[Learn More About Agentic ToolingDiscover how to build powerful applications with real-time web search and code execution](https://console.groq.com/docs/compound) 

### Use Cases

Realtime Web Search

Automatically access up-to-date information from the web using the built-in web search tool.

Code Execution

Execute Python code automatically using the code execution tool powered by [E2B](https://e2b.dev/).

Code Generation and Technical Tasks

Create AI tools for code generation, debugging, and technical problem-solving with high-quality multilingual support.

### Best Practices

* Use system prompts to improve steerability and reduce false refusals. Compound mini is designed to be highly steerable with appropriate system prompts.
* Consider implementing system-level protections like Llama Guard for input filtering and response validation.
* Deploy with appropriate safeguards when working in specialized domains or with critical content.

### [Quick Start](#quick-start)

Experience the capabilities of `groq/compound-mini` on Groq:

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
    model="groq/compound-mini",
    messages=[
        {
            "role": "user",
            "content": "Explain why fast inference is critical for reasoning models"
        }
    ]
)
print(completion.choices[0].message.content)
```
