<!-- source: https://aistudio.google.com/docs/models/gemini-omni-flash.md -->

# Gemini Omni Flash

Gemini Omni Flash is a high-performance model for fast, conversational video
generation and editing. It excels at turning text and images into video,
lets you refine and edit generated videos through natural language
conversations using the Interactions API, and supports video extension,
resolution upscaling, and advanced interpolation.

{% button href="https://aistudio.google.com?model=gemini-omni-1.1-flash" variant="ais" %}Try in Google AI Studio{% /button %}

## Documentation  {% id="documentation" %}

Visit the [Gemini Omni Flash](/docs/omni)
page for full coverage of features and capabilities.

## gemini-omni-1.1-flash  {% id="gemini-omni-1.1-flash" %}

{% table variant="model" %}
  * Property
  * Description

  ---

  *     {% section class="model-property" %}
  {% icon name="id_card" /%}Model code

    {% /section %}

  * **Gemini API**
    `gemini-omni-1.1-flash`

  ---

  *     {% section class="model-property" %}
  {% icon name="save" /%}Supported data types

    {% /section %}

  *     **Input** Text, Image, Video (up to 10s for editing and extension)

    **Output** Video


  ---

  *     {% section class="model-property" %}
  {% icon name="token_auto" /%}Limits

    {% /section %}

  *     **Context window** 1,048,576 tokens

    **Output video** 3s-10s (360p/720p/1080p/4K, 24 FPS)


  ---

  *     {% section class="model-property" %}
  {% icon name="123" /%}Versions

    {% /section %}

  *     Read the [model version patterns](/docs/models#model-versions) for more details.

    *   Stable: `gemini-omni-1.1-flash`
    *   Preview: `gemini-omni-flash-preview`


  ---

  *     {% section class="model-property" %}
  {% icon name="calendar_month" /%}Latest update

    {% /section %}

  * August 2026
{% /table %}
