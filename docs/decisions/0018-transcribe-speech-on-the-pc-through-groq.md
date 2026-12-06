# ADR-0018: Transcribe speech on the PC through Groq Whisper

## Status

Accepted — 1 December 2026. Supersedes
[ADR-0005](0005-use-whisper-small-q5-for-offline-stt.md). The transport of the
recording is [ADR-0007](0007-send-push-to-talk-audio-as-raw-wav-over-http.md).
The interpreter that reads the transcription is
[ADR-0004](0004-use-api-provider-for-stock-interpretation.md).

The team moved transcription to the PC on 22 October 2026, when ADR-0007 was
accepted. This record documents that decision, which until now only appeared
as context in ADR-0007, and replaces the offline candidate of ADR-0005.

## Context

The Plan required speech-to-text on the Raspberry Pi 3, without Internet, and
RNF01 requires an interpreted operation in under 5 s after the end of the
command, with 10 s as the acceptable maximum.

ADR-0005 proposed whisper.cpp with Whisper Small Q5_1 on the Pi, pending
hardware validation. That validation ran on 10 October 2026 over SSH, with the
six basic and habitual corpus audios and `openai/gpt-oss-20b` on the PC
(`reports/audio-stt-llm/pi_ssh_*`). Mean transcription time per audio on the
Pi was about 21.7 s with Tiny, 47.2 s with Base and 161 s with Small Q5_1.
None of them meets the 10 s maximum, before adding interpretation.

On the PC, the Groq comparison of 15 October 2026 over the ten corpus audios
(`reports/audio-stt-llm/groq_whisper_compare_20261015_174452_bdf84016`)
measured a mean transcription request of 1.03 s for `whisper-large-v3` and
0.98 s for `whisper-large-v3-turbo`, with 9/10 and 10/10 exact JSON results.
Those times include the network. The same run hit the tokens-per-minute limit
of `openai/gpt-oss-20b` and retried, so its total time with waits (5.81 s mean
for turbo) is not a model latency.

## Decision

1. The Raspberry Pi does not transcribe. It sends the push-to-talk WAV to the
   PC as ADR-0007 describes.
2. The PC transcribes with `whisper-large-v3-turbo` through the Groq API
   (`pc.speech_to_text.GroqWhisperTranscriber`), selected with
   `VOICESTOCK_AUDIO_PIPELINE=groq`. The model is configurable with
   `VOICESTOCK_STT_MODEL`.
3. The API key stays on the PC. The Raspberry Pi keeps no route to the
   Internet during operation.
4. `src/pi/speech_to_text` (the whisper.cpp adapter) stays in the repository
   as evaluation tooling. It is not wired into `voicestock-pi`.

## Alternatives considered

- Whisper Tiny, Base or Small on the Pi (ADR-0005): measured above RNF01.
- Vosk on the Pi: designed for real time on small boards, but its word error
  rate on the PC was higher than Whisper's, and it was not measured on the Pi.
  Kept as the local alternative if the system must run without Internet.
- Transcribing on the PC with a local model: possible, but it needs a PC with
  enough CPU or GPU and was not measured against RNF01.

## Consequences

- The Plan's goal of recognizing speech without Internet is no longer met. The
  PC needs Internet through its second interface, and voice commands stop when
  the PC, its Internet connection or Groq are unavailable. Manual operations on
  the Pi web page keep working.
- The operator's voice is sent to a third party. A real deployment must inform
  the user or switch to a local engine.
- The free tier limits transcription to 20 requests per minute and 2000 per
  day. Interpretation has its own token limits (see ADR-0004).
- The Pi no longer needs the whisper.cpp build or the model files.

## Related work

- [Speech-to-text engine evaluation](../research/speech-to-text-engine-evaluation.md)
- [Groq audio pipeline benchmark](../testing/groq-audio-pipeline-benchmark.md)
- [PC audio pipeline setup](../setup/pc-audio-pipeline.md)
