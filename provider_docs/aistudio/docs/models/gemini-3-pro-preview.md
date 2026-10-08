<!-- source: https://aistudio.google.com/docs/models/gemini-3-pro-preview.md -->

# Gemini 3 Pro preview

{% callout type="warning" %}
  Gemini 3 Pro Preview is [deprecated](/docs/deprecations) and has been shut down March 9, 2026. Migrate to [Gemini 3.1 Pro Preview](/docs/models/gemini-3.1-pro-preview) to avoid service disruption.

{% /callout %}

## gemini-3-pro-preview  {% id="gemini-3-pro-preview" %}

{% table variant="model" %}
  * Property
  * Description

  ---

  *     {% section class="model-property" %}
  {% icon name="id_card" /%}Model code

    {% /section %}

  * `gemini-3-pro-preview`

  ---

  *     {% section class="model-property" %}
  {% icon name="save" /%}Supported data types

    {% /section %}

  *     **Inputs** Text, Image, Video, Audio, and PDF

    **Output** Text


  ---

  *     {% section class="model-property" %}
  {% icon name="token_auto" /%}Token limits{% sup %}[[*]](/docs/tokens){% /sup %}

    {% /section %}

  *     **Input token limit** 1,048,576

    **Output token limit** 65,536


  ---

  *     {% section class="model-property" %}
  {% icon name="handyman" /%}Capabilities

    {% /section %}

  *     {% section class="three-column-grid" %}
  {% section %}
  **Audio generation**

  {% badge type="not-supported" /%}

  {% /section %}

  {% section %}
  **Batch API**

  {% badge type="supported" /%}

  {% /section %}

  {% section %}
  **Caching**

  {% badge type="supported" /%}

  {% /section %}

  {% section %}
  **Code execution**

  {% badge type="supported" /%}

  {% /section %}

  {% section %}
  **Computer use**

  {% badge type="not-supported" /%}

  {% /section %}

  {% section %}
  **File search**

  {% badge type="supported" /%}

  {% /section %}

  {% section %}
  **Function calling**

  {% badge type="supported" /%}

  {% /section %}

  {% section %}
  **Grounding with Google Maps**

  {% badge type="not-supported" /%}

  {% /section %}

  {% section %}
  **Image generation**

  {% badge type="not-supported" /%}

  {% /section %}

  {% section %}
  **Live API**

  {% badge type="not-supported" /%}

  {% /section %}

  {% section %}
  **Search grounding**

  {% badge type="supported" /%}

  {% /section %}

  {% section %}
  **Structured outputs**

  {% badge type="supported" /%}

  {% /section %}

  {% section %}
  **Thinking**

  {% badge type="supported" /%}

  {% /section %}

  {% section %}
  **URL context**

  {% badge type="supported" /%}

  {% /section %}

    {% /section %}


  ---

  *     {% section class="model-property" %}
  {% icon name="123" /%}Versions

    {% /section %}

  *     Read the [model version patterns](/docs/models#model-versions) for more details.

    *   *Shut down*: `gemini-3-pro-preview`


  ---

  *     {% section class="model-property" %}
  {% icon name="calendar_month" /%}Latest update

    {% /section %}

  * November 2025

  ---

  *     {% section class="model-property" %}
  {% icon name="id_card" /%}Model card

    {% /section %}

  * [Model card](https://deepmind.google/models/model-cards/gemini-3-pro/)
{% /table %}
