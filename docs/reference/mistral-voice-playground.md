# Mistral Voice Playground — initial UX and feature reference

Date: 2026-12-24

## Scope and evidence

The Mistral Studio **Audio / Speech to text** playground is the initial workflow
reference for ProtokollPal. This is a planning reference, not an implemented
feature vertical slice.

Inspected with Playwright using public, read-only pages only:

- [Public Voxtral Transcribe 2 announcement](https://mistral.ai/news/voxtral-transcribe-2/)
- [Public 55-second Audio playground demo](https://www.youtube.com/watch?v=93ZAhW3bk8g),
  including frames at 5, 10, 15, 21, 27, 45, and 52 seconds
- [Direct editor URL](https://console.mistral.ai/build/audio/speech-to-text)

The editor redirects to Mistral login. No credentials were entered, no audio was
uploaded, and no paid transcription was submitted. Findings therefore come from
the public demo and announcement, not a complete interactive evaluation.

## Observed workflow

`Configure → Choose file → Upload/Transcribe → Review with audio → Download`

### 1. Configuration before upload

The demo shows a configuration card above the upload action:

- Transcription model dropdown (`voxtral-mini-latest` and `voxtral-mini-2602`
  appear at different points in the demo).
- Language dropdown with **Auto-detect** and a searchable language list.
- **Diarize** toggle with help text, enabled in the demo.
- **Timestamps** segmented control: **Off / Segment / Word**, with Segment
  selected.
- **Context bias** input for names and domain vocabulary.

The public announcement additionally documents up to 100 context-bias words or
phrases, with English optimized and other languages experimental.

### 2. Upload and processing

The reference dropzone states up to 10 files, MP3/WAV/M4A/FLAC/OGG, and up to
1024 MB each. These are **Mistral's limits**, not automatic ProtokollPal
requirements. ProtokollPal retains its existing variable-format and up-to-2-GB
plan unless separately changed; batch upload is not silently adopted.

The processing page has an explicit centered **Uploading / Transcribing** state.

### 3. Transcript review workspace

The result workspace provides:

- Persistent left navigation and an organization/workspace header.
- A main header with the filename and **Code**, **Transcribe**, and **Download**
  actions.
- Transcript rows containing a speaker avatar/label, start–end timestamps, and
  text.
- A subtle selected/current-row state.
- A synchronized waveform/timeline and playhead below the transcript, linking
  audio position to the visible transcript.

The demo does not prove speaker renaming, drag/drop segment editing, or any
particular export format; those remain ProtokollPal feature decisions.

## ProtokollPal planning decisions

| Reference pattern | Initial ProtokollPal interpretation |
|---|---|
| Model dropdown | Keep transcription model configuration separate from the LLM revision/summary model; select the exact transcription default during Issue #5 implementation. |
| Language auto-detect/search | Add language auto-detection and optional explicit language selection to transcription planning. |
| Diarize toggle | Expose remote Mistral diarization as an option; local pyannote remains deferred. |
| Off/Segment/Word timestamps | Keep segment timestamps as the baseline and evaluate word-level timestamps as an option. |
| Context bias | Add optional domain vocabulary/context-bias terms to transcription planning, subject to current Mistral API validation. |
| Explicit processing state | Show uploading, preprocessing, transcription, and failure states rather than an unlabelled spinner. |
| Speaker/timestamp rows | Use readable rows with speaker identity, start–end times, text, and a clear current/selected state. |
| Synchronized waveform | Plan audio playback with a waveform/playhead and current-segment highlighting in the review workspace. |
| Download action | Keep export prominent in the transcript header; formats remain Markdown/PDF/DOCX/ODT under Issue #8. |

TTS, voice cloning, realtime voice agents, and the playground's Code-sample
action are outside the current ProtokollPal protocol-transcription scope.

## Visual design boundary

Use the reference for **workflow, information hierarchy, and interaction
patterns only**. Implementation must use standard Vuetify components, layouts,
utilities, and the default theme. Do not copy Mistral's logo, colors, fonts,
marketing assets, or establish a parallel design system. See
`docs/adr/0006-use-standard-vuetify-design.md` and
`docs/adr/0008-use-voice-playground-as-ux-reference.md`.
