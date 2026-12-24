# ProtokollPal Project Constitution

These rules govern all ProtokollPal contributions. They supplement the ADRs in `docs/adr/` and the practical commands in `docs/testing.md`.

## 1. Test-driven development is mandatory

- Write a failing test that describes the required behavior before writing the production implementation.
- Follow red → green → refactor in small, reviewable steps.
- Do not implement a feature first and add tests afterward. If existing scaffold code predates this rule, cover changes with tests before extending it.
- Every bug fix starts with a test that reproduces the bug.
- Tests must assert observable behavior and important failure paths, not only implementation details.

## 2. Use the right test level

- Unit tests are fast, deterministic, and require no external services.
- Infrastructure and integration tests use **Testcontainers** with real PostgreSQL, RustFS, Keycloak, RefArch Gateway, or other required components. Do not replace those components with H2, localstack substitutes, or infrastructure mocks in integration tests.
- Provider tests use fake adapters or mock HTTP transports so CI does not need real Mistral credentials.
- Contract and end-to-end tests cover gateway routing, OIDC/token relay, upload authorization, transcript revisions, and exports.
- Integration tests must fail when their required container provider is unavailable; they must not silently skip and create a false green build.

## 3. Podman Compose is the container provider

- **Podman Compose** is the canonical provider for local development and CI container workflows.
- Dockerfiles must remain OCI-compatible and build with Podman.
- Testcontainers uses the rootless Podman socket. Ryuk is disabled for rootless Podman as documented by Testcontainers.
- Do not require Docker Desktop or silently fall back to Docker when Podman is unavailable. Report and fix the provider problem instead.

## 4. Keep the agreed architecture

- Use the prebuilt **RefArch Gateway**; do not create custom gateway source code.
- Use **RustFS**, not MinIO, for S3-compatible object storage.
- Use Keycloak OIDC at the gateway and enforce authorization in application services.
- The initial AI integration is Mistral-only. Local pyannote diarization is deferred to Phase 4 and requires a new evaluation/ADR before implementation.
- Raw provider output remains immutable. Manual corrections and LLM output create audited revisions.

## 5. Keep runtimes current and supportable

- Node 26 with pnpm.
- Python 3.14 managed by uv, with `uv.lock` committed.
- Java 25 LTS for application services.
- Use current stable, broadly supported Spring versions with canonical, resolvable Maven Central coordinates; no snapshots.
- Infrastructure images are pinned to reviewed stable versions. Upgrade deliberately and verify compatibility.

## 6. Protect people and their data

- Development credentials must never be reused in shared or production environments.
- Voice recordings and reference profiles require explicit consent, retention, access, export, and deletion rules before production use.
- Remote-provider data processing requires approval before real audio or transcripts are sent.
- Secrets do not belong in Git. Public example values must be unmistakably development-only.

## 7. Use standard Vuetify design

- Build the frontend with standard Vuetify components, layout patterns, utility classes, and the default theme.
- Do not introduce a bespoke design system, custom theme variables, font packs, custom global CSS, gradients, or a parallel component library.
- A deviation requires a demonstrated functional or accessibility need and an ADR.
- Logo and brand assets remain minimal and must not introduce a parallel design system.

## 8. Generate complete CycloneDX SBOMs

- CI must generate and validate a CycloneDX 1.7 aggregate and upload it with the ecosystem and image documents as a workflow artifact.
- Coverage includes direct and transitive runtime, development, build, and test dependencies as applicable, plus application and infrastructure OCI image contents, base OS packages, and runtimes.
- Use supported generators: the CycloneDX Maven plugin, pnpm's native `sbom` command, `cyclonedx-bom` against the frozen uv environment, Syft for OCI images, and CycloneDX CLI for merge/validation. Do not hand-serialize dependency graphs or describe a runtime-only SBOM as complete.
- A missing required input or validation error fails CI. Generated SBOM JSON is not committed, so stale inventories cannot be mistaken for current ones.

## 9. Definition of done

A change is done only when:

- The new or changed behavior has tests written according to TDD.
- Relevant unit and Testcontainers tests pass with Podman.
- Affected OCI images build and `podman compose config` validates.
- Affected SBOM inputs are generated, merged, and validated in CI.
- Documentation, roadmap, issues, and ADRs match the change.
- No secrets, generated build output, or unnecessary dependencies are committed.
