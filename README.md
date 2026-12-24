# ProtokollPal

ProtokollPal is a microservices application for media upload, audio preprocessing, speaker diarization, transcription, timestamped transcript editing, LLM-assisted protocols, and document export. It is loosely based on the [Munich Reference Architecture](https://refarch.oss.muenchen.de/).

## Current status

The foundation and authorized media-upload vertical slice are implemented: MP4, WAV, MP3, M4A, FLAC, and OPUS/OGG intents, direct private RustFS uploads up to 2 GB, single/multipart resume, content and size validation, and version-pinned originals. FFmpeg preprocessing, transcription, diarization, editing, LLM revision, and exports remain planned. The AI integration is Mistral-only. Local pyannote diarization is deliberately deferred to a later phase; see `docs/roadmap.md` and `docs/adr/0003-defer-local-pyannote-diarization.md`.

**TDD is mandatory.** Read [CONSTITUTION.md](CONSTITUTION.md) and [docs/testing.md](docs/testing.md) before contributing.

## Stack

- **Gateway:** Prebuilt [RefArch Gateway 1.10.2](https://refarch.oss.muenchen.de/gateway.html) with Keycloak OIDC, cookie-to-JWT mapping, CSRF protection, and token relay. No custom gateway code.
- **Backend:** Java 25 LTS, Spring Boot 4.2.1, Maven, Spring Security resource server, PostgreSQL, Flyway, OpenAPI, Testcontainers.
- **Frontend:** Node 26, Vue 3, TypeScript, Vite, standard Vuetify components/default theme, pnpm.
- **AI:** Python 3.14 via uv, FastAPI, asynchronous provider boundary, Mistral provider adapters, Testcontainers.
- **Infrastructure:** Podman Compose, Keycloak 26.8.4, PostgreSQL 19, RustFS 1.1.0.

## Repository layout

```text
ProtokollPal/
├── frontend/
├── services/
│   ├── backend/
│   └── ai/
├── deploy/keycloak/
├── docs/adr/
├── scripts/
├── sbom/
├── compose.yaml
├── CONSTITUTION.md
├── .env.example
└── README.md
```

## Quick start

Prerequisites: Podman with the Compose provider. Install the provider in an isolated uv tool environment if needed:

```bash
uv tool install --python 3.14 podman-compose==1.6.0
export PODMAN_COMPOSE_PROVIDER=podman-compose
cp .env.example .env
podman compose up --build
```

For local development outside containers, use Java 25 LTS with Maven, Node 26 with pnpm, and Python 3.14 managed by uv. Testcontainers additionally needs the rootless Podman socket; see [docs/testing.md](docs/testing.md).

Open <http://localhost:8080> and sign in with the local demo user `demo` / `demo`.

Additional local interfaces:

- Keycloak administration: <http://localhost:8100/auth> (`admin` / `admin-dev` from `.env.example`).
- RustFS console: <http://localhost:9001> (credentials from `.env`).
- Gateway health: <http://localhost:8080/actuator/health>.
- Browser-session backend status after login: <http://localhost:8080/api/backend/v1/status>.
- Browser-session AI health after login: <http://localhost:8080/api/ai/health>.
- JWT client routes for machine tests: `/clients/backend/v1/status` and `/clients/ai/health` with a bearer token from the `protokollpal` realm.

Local ports are fixed at `8080`, `8100`, `9000`, and `9001` so the realm redirect URIs and issuer configuration stay consistent. Change them only together with the realm and URL configuration.

Stop the environment with `podman compose down`. Add `-v` only when you intentionally want to delete local PostgreSQL and RustFS data.

## Development and verification

Each application service has its own README with local commands. The gateway is the prebuilt RefArch image configured in `compose.yaml`; there is no custom gateway source directory.

```bash
podman compose build
podman compose ps
podman compose logs -f gateway
podman compose config --quiet
```

Unit tests, Testcontainers integration tests, and the required Podman socket setup are documented in [docs/testing.md](docs/testing.md). Integration tests fail explicitly when Podman is unavailable; they are never silently skipped.

CI includes `scripts/smoke_browser_login.py` and `scripts/smoke_browser_upload.py`. They follow a fresh Keycloak authorization-code login, call the browser `/api/*` routes with the resulting session and CSRF token, and verify direct presigned RustFS upload, restricted CORS, private objects, and version pinning. The default run does not prove refresh-before-relay; an optional expiry test is documented in the testing guide.

Full CycloneDX 1.7 SBOMs cover application dependencies, development/build dependencies, and application/infrastructure OCI images. CI merges and validates the required inputs and uploads the `protokollpal-sbom` artifact; see [sbom/README.md](sbom/README.md).

## Task tracking

Planned work is tracked in [GitHub Issues](https://github.com/freinold/ProtokollPal/issues). The foundation is [#1](https://github.com/freinold/ProtokollPal/issues/1), logo and brand assets are [#2](https://github.com/freinold/ProtokollPal/issues/2), current media upload work is [#3](https://github.com/freinold/ProtokollPal/issues/3), and the deferred local-pyannote evaluation is [#9](https://github.com/freinold/ProtokollPal/issues/9). The initial Mistral Voice Playground UX/feature reference is [#12](https://github.com/freinold/ProtokollPal/issues/12), documented in [docs/reference/mistral-voice-playground.md](docs/reference/mistral-voice-playground.md).

## Security and licensing

The credentials in `.env.example` and `deploy/keycloak/realm-export.json`, including the integration-test client, are **development-only values intended for a local laptop**. They are public because this repository is public; never reuse them in a shared or production environment. Replace them and review hostname, TLS, CORS, CSRF, and secret management before deployment.

Voice recordings and reference profiles can be sensitive or biometric data. Retention, consent, deletion, and remote-provider data-processing rules must be defined before production use.

ProtokollPal is released under the [MIT License](LICENSE).
