<!-- source: https://aistudio.google.com/docs/models/lyria-3-pro-preview.md -->

# Lyria 3 Pro preview

Lyria 3 Pro Preview is Google's flagship music generation model. It is
optimized for generating full-length songs with complex structural coherence,
including multiple verses, choruses, and bridges. It generates high-quality,
48kHz stereo audio from text prompts or image inputs.

{% button href="https://aistudio.google.com/prompts/new_chat?model=lyria-3-pro-preview" variant="ais" %}Try in Google AI Studio{% /button %}

## Documentation  {% id="documentation" %}

Visit the [Music Generation](/docs/music-generation) guide for full
coverage of features and capabilities.

## lyria-3-pro-preview  {% id="lyria-3-pro-preview" %}

{% table variant="model" %}
  * Property
  * Description

  ---

  *     {% section class="model-property" %}
  {% icon name="id_card" /%}Model code

    {% /section %}

  * `lyria-3-clip-preview`

  ---

  *     {% section class="model-property" %}
  {% icon name="save" /%}Supported data types

    {% /section %}

  * **Inputs**
    Text and Image
    **Output**
    Audio (MP3), Text (Lyrics)

  ---

  *     {% section class="model-property" %}
  {% icon name="token_auto" /%}Token limits[[*]](/docs/tokens)

    {% /section %}

  * **Input token limit**
    131,072

  ---

  *     {% section class="model-property" %}
  {% icon name="handyman" /%}Capabilities

    {% /section %}

  *     {% section class="three-column-grid" %}
  {% section %}
  **Audio generation** Supported

  {% /section %}

  {% section %}
  **Batch API** Not supported

  {% /section %}

  {% section %}
  **Caching** Not supported

  {% /section %}

  {% section %}
  **Code execution** Not supported

  {% /section %}

  {% section %}
  **File search** Not supported

  {% /section %}

  {% section %}
  **Function calling** Not supported

  {% /section %}

  {% section %}
  **Grounding with Google Maps** Not supported

  {% /section %}

  {% section %}
  **Image generation** Not supported

  {% /section %}

  {% section %}
  **Live API** Not supported

  {% /section %}

  {% section %}
  **Search grounding** Not supported

  {% /section %}

  {% section %}
  **Structured outputs** Not supported

  {% /section %}

  {% section %}
  **Thinking** Not supported

  {% /section %}

  {% section %}
  **URL context** Not supported

  {% /section %}

    {% /section %}


  ---

  *     {% section class="model-property" %}
  {% icon name="123" /%}Versions

    {% /section %}

  * Read the [model version patterns](/docs/models#model-versions) for more details.
    Preview: `lyria-3-clip-preview`
    Preview: `lyria-3-pro-preview`

  ---

  *     {% section class="model-property" %}
  {% icon name="calendar_month" /%}Latest update

    {% /section %}

  * March 2026
{% /table %}
