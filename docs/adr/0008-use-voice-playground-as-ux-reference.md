# 8. Use Mistral Voice Playground as the initial UX reference

Date: 2026-12-24

## Status

Accepted

## Context

ProtokollPal needs an initial transcription and transcript-review workflow before
business features are implemented. Mistral's Audio / Speech to text playground
provides a relevant public reference for configuration, upload, processing,
timestamped speaker transcripts, synchronized audio, and download actions.

The interactive editor requires authentication. Public product announcements and
a public demo video were inspected instead; no credentials, uploads, or paid
requests were used.

## Decision

Use the Mistral Voice Playground as the initial **workflow and feature
reference**: configure, upload, process, review with synchronized audio, and
export. Plan for model/language selection, remote diarization, timestamp
granularity, context biasing, explicit processing states, speaker/timestamp rows,
current-segment highlighting, and a prominent Download action.

This does not replace ProtokollPal's requirements. Existing variable formats and
the up-to-2-GB upload plan remain unless separately changed. Batch limits, TTS,
voice cloning, realtime agents, and Code samples are not adopted implicitly.

Visual implementation remains bound by ADR 0006: standard Vuetify components and
the default theme. Mistral visual identity and assets are not copied.

## Consequences

- Later feature issues can design against a concrete, evidence-based workflow.
- Transcription and LLM model settings remain separate concerns.
- Synchronized audio and current-segment highlighting become explicit review
  workspace requirements rather than implicit assumptions.
- Exact model defaults, diarization defaults, batch behavior, and word-level
  timestamp support still require feature-level verification against current
  Mistral APIs.
- The evidence and its authentication limits are recorded in
  `docs/reference/mistral-voice-playground.md`.

## References

- https://console.mistral.ai/build/audio/speech-to-text
- https://mistral.ai/news/voxtral-transcribe-2/
- https://www.youtube.com/watch?v=93ZAhW3bk8g
- `docs/reference/mistral-voice-playground.md`
- `docs/adr/0006-use-standard-vuetify-design.md`
