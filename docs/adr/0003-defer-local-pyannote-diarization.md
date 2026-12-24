# 3. Defer local pyannote diarization

Date: 2026-12-24

## Status

Accepted

## Context

Local pyannote diarization with reference-profile matching was considered as an alternative to Mistral diarization. It adds model licensing, Hugging Face authentication, model caching, embedding storage, CPU/GPU packaging, and timestamp-alignment complexity. The user explicitly requested to skip it for now and keep it only as a later-phase plan.

## Decision

The initial scaffold and first media vertical slice use Mistral for diarization, transcription, and LLM processing. Do not add pyannote dependencies, model configuration, or GPU workers in the current phase.

Revisit local pyannote after the Mistral vertical slice is working. The later phase should evaluate CPU-first diarization plus embedding-based reference-profile matching, exact model conditions, accuracy, and processing time.

## Consequences

- The initial AI image and tests remain smaller and simpler.
- Provider interfaces should still keep diarization replaceable so a local adapter can be added later.
- Local diarization would not by itself make the system offline; transcription and LLM calls would still require a separate decision.
