# What the provider docs revealed in dotbd_voip

Reading the five documentation sets against the module found 9 defects, all
fixed on 2026-10-03 and covered by tests (173 passing) and real calls. The
open items below are improvements, not defects.

## Fixed

| Severity | Provider | Defect | Doc that shows it | Fix |
| --- | --- | --- | --- | --- |
| High | Vapi | A Vapi call that ended because the account had no credits, hit its concurrency or daily limit was recorded as completed and never moved to the fallback provider | `vapi/api-reference/calls/get.md` (`endedReason` values such as `call.start.error-subscription-insufficient-credits`) | Credit and limit end reasons rest the Vapi line and requeue the call for the next provider |
| High | Vapi | Busy, unanswered and voicemail calls were marked completed | same page (`customer-busy`, `customer-did-not-answer`, `voicemail`) | Marked failed with a plain reason |
| High | Gemini, ElevenLabs | Used-up prepaid credits (HTTP 402) were not seen as a quota, so the provider was retried on every call instead of falling back | `gemini/gemini-api/docs/api-errors.md` (`payment_required`), `elevenlabs/docs/eleven-api/resources/errors.md` (`insufficient_credits`) | 402 rests the provider; the next one answers |
| High | Gemini Live | An AI phone call longer than about 10 minutes dropped: connections end after ~10 minutes, audio sessions after 15 without compression, and the token expired at 20 minutes | `gemini/gemini-api/docs/live-api/session-management.md`, `live-api/ephemeral-tokens.md` | Context compression on, 60-minute phone tokens, reconnect with the resumption handle on GoAway or a dropped connection; verified on a real call |
| Medium | All | A refused API key (401/403) was tried with every model of that key on every call | Gemini and ElevenLabs error tables | The whole line rests for an hour with "API key refused" on its form |
| Medium | Gemini, ElevenLabs | A retired model (404 `model_not_found`) or one the account may not use (403 `model_access_denied`) was retried first on every call | same error tables | That model rests for a day; the others keep working |
| Medium | Gemini, Groq | Temporary errors 408, 500, 502, 504 and Groq's 498 (flex capacity) counted as hard failures | `gemini/gemini-api/docs/troubleshooting.md`, `groq/docs/errors.md` | Short rest, like a rate limit |
| Low | Groq | Voice requests sent an undocumented `sample_rate` field | `groq/docs/api-reference.md` (audio/speech parameters) | Removed |
| Low | All | A preferred model was honoured only for Gemini | n/a | Any provider |

Already confirmed by the docs during the real-call tests: Gemini 3.8 TTS reads
the request text verbatim (style belongs in `speech_metadata.style`), which is
why the old style instruction was spoken aloud on calls
(`gemini/gemini-api/docs/speech-generation.md`).

## Checked and correct

- Gemini `generateContent` "remains fully supported"; no model the module uses
  has a shutdown date (`deprecations.md`). `gemini-3.1-flash-tts-preview` is
  deprecated in favour of the 3.8 TTS models; it is only a third fallback.
- Groq model IDs, the default voice `austin`, and the `retry-after` header the
  module reads (`groq/docs/models.md`, `rate-limits.md`, `text-to-speech.md`).
- ElevenLabs `speed`, `similarity_boost`, `pcm_*` formats, Bengali support and
  the subscription usage fields (`api-reference/text-to-speech/convert.md`,
  `api-reference/user/subscription/get.md`).
- Vapi `POST /call` fields `assistantId`, `phoneNumberId`, `customer.number`,
  `assistantOverrides` (`api-reference/calls/create.md`).

## Improvements worth adding

| Area | Idea | Source |
| --- | --- | --- |
| Voice quality | Pass a delivery style through Gemini TTS `speech_metadata.style` (warm, clear, slightly faster) without it being spoken | `gemini/.../speech-generation.md` |
| Telephony audio | Ask ElevenLabs for `pcm_8000` / `ulaw_8000` directly, avoiding a resample for the phone line | `elevenlabs/.../text-to-speech/convert.md` |
| Groq usage | Read `x-ratelimit-remaining-*` headers to pause before a 429 instead of after | `groq/docs/rate-limits.md` |
| Vapi resilience | Configure a voice fallback plan on the Vapi assistant so a voice-provider outage does not end the call | `vapi/voice-fallback-plan.md` |
| Vapi accuracy | Store `endedReason`, cost and duration on the job for the dashboard | `vapi/api-reference/calls/get.md` |
| Gemini cost | Show `cachedContentTokenCount` and thinking tokens separately in usage | `gemini/.../tokens.md` |
| Groq transcription | Groq returns no token usage for audio; record audio seconds for its hourly/daily audio limits (ASH/ASD) | `groq/docs/rate-limits.md` |
| New provider jobs | ElevenLabs Agents and its SIP-trunk outbound calls could be another phone-agent fallback beside Vapi | `elevenlabs/docs/eleven-agents/overview.md`, `api-reference/sip-trunk/outbound-call.md` |
