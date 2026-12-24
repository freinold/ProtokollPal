# Feature roadmap

## Phase 1 — Foundation scaffold (completed)

- Monorepo and Git repository.
- Prebuilt RefArch Gateway 1.10.2 with Keycloak OIDC, cookie-to-JWT mapping, and token relay; no custom gateway code.
- Spring Boot backend with PostgreSQL/Flyway and OpenAPI.
- Vue/Vuetify frontend shell using standard components and the default theme; no bespoke design system.
- FastAPI AI service and asynchronous provider boundary; the media worker follows with Phase 2.
- Podman Compose with Keycloak, PostgreSQL, and RustFS.
- Mandatory TDD, Testcontainers integration tests, OCI builds, and CI checks.
- Fresh browser OIDC/login relay smoke tests and full CycloneDX 1.7 SBOMs for application, development, and infrastructure components.
- Initial Mistral Voice Playground UX/feature reference documented; later business features are tracked separately.

## Phase 2 — Media and transcription vertical slice (current)

- Variable audio/video upload up to 2 GB using authorized, short-lived presigned RustFS uploads.
- FFmpeg content validation and preprocessing: extraction, mono downmix, 16 kHz PCM WAV, loudness normalization.
- Mistral transcription and diarization with reusable speaker reference clips.
- Voice Playground-inspired configuration: transcription model separate from the LLM model, language auto-detect/optional selection, remote diarization toggle, Off/Segment/Word timestamp options, and optional context-bias vocabulary.
- Canonical timestamped transcript segments and explicit uploading, preprocessing, transcription, and failure states.
- Original media, normalized audio, and raw provider responses stored in RustFS.

## Phase 3 — Editing, LLM, and export

- Full user editing of text, timestamps, speaker mappings, and segment assignments.
- Voice Playground-inspired review workspace with speaker/timestamp rows, current-segment highlighting, synchronized waveform/audio playback, and a prominent export action, implemented with standard Vuetify.
- Immutable raw transcript plus audited manual and LLM revisions.
- Mistral revision and summary/protocol generation.
- Java backend export module for Markdown, PDF, DOCX, and ODT from one canonical protocol document.

## Phase 4 — Optional local diarization (deferred)

- Evaluate local pyannote-audio diarization after the Mistral vertical slice works.
- Include embedding-based matching to reusable reference voice profiles.
- Start with a CPU worker; add a separate NVIDIA GPU profile only if measurements justify it.
- Verify exact model cards, user conditions, Hugging Face authentication, model caching, accuracy, and processing time before implementation.
- Local diarization alone does not make the system offline: transcription and LLM calls remain remote unless separately changed.

## Cross-cutting production work

- Retention, consent, access, export, and deletion rules for voice data.
- Remote-provider data-processing approval.
- Non-local RustFS deployment, secret management, TLS, backup, monitoring, and deployment manifests.

## GitHub task tracking

- Phase 1: [#1 Foundation scaffold and CI](https://github.com/freinold/ProtokollPal/issues/1), [#2 Logo and brand assets](https://github.com/freinold/ProtokollPal/issues/2).
- Phase 2: [#3 Media upload](https://github.com/freinold/ProtokollPal/issues/3), [#4 FFmpeg preprocessing](https://github.com/freinold/ProtokollPal/issues/4), [#5 Mistral transcription/diarization/timestamps](https://github.com/freinold/ProtokollPal/issues/5).
- Phase 3: [#6 Versioned editing](https://github.com/freinold/ProtokollPal/issues/6), [#7 LLM revision and summaries](https://github.com/freinold/ProtokollPal/issues/7), [#8 Java document export](https://github.com/freinold/ProtokollPal/issues/8).
- Cross-cutting UX: [#12 Mistral Voice Playground reference](https://github.com/freinold/ProtokollPal/issues/12), with evidence in `docs/reference/mistral-voice-playground.md` and ADR 0008.
- Phase 4: [#9 Deferred local pyannote evaluation](https://github.com/freinold/ProtokollPal/issues/9).
- Production: [#10 Voice-data governance](https://github.com/freinold/ProtokollPal/issues/10), [#11 Deployment and operations](https://github.com/freinold/ProtokollPal/issues/11).
