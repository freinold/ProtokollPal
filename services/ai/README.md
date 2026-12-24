# ProtokollPal AI service

Python 3.14 FastAPI scaffold with an application factory, structured JSON logs,
correlation IDs, settings for Mistral/PostgreSQL/RustFS, and an injectable
provider contract. The Mistral HTTP client is lazy; provider tests use fakes or
mock transports and make no remote calls. Audio preprocessing and local
pyannote diarization are intentionally deferred.

## Setup and verification

```bash
cd services/ai
uv sync --frozen
uv run pytest -m 'not integration'
uv run ruff check .
uv run ruff format --check .
```

`.python-version` selects Python 3.14; uv sync uses its managed interpreter and
the default development dependency group. `uv.lock` pins the complete graph.
`httpx2` is an intentional test dependency: Starlette's current `TestClient`
automatically prefers it when installed. The application's provider HTTP client
continues to use `httpx`; see https://starlette.dev/testclient/.

PostgreSQL and RustFS integration tests use Testcontainers and carry the
`integration` marker. Configure the rootless Podman socket as described in
`docs/testing.md`, then run:

```bash
export DOCKER_HOST=unix://${XDG_RUNTIME_DIR}/podman/podman.sock
export TESTCONTAINERS_RYUK_DISABLED=true
uv run pytest -m integration
```

Run the complete suite with `uv run pytest` when Podman is available. Integration
tests fail explicitly when the provider is unavailable; they are not skipped.

## Configuration and run

```bash
cp .env.example .env
# Set MISTRAL_API_KEY and the PostgreSQL/RustFS values for your environment.
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/ready
curl http://127.0.0.1:8000/api/v1
```

`/health` is liveness. `/ready` checks only local provider readiness and returns
503 when the Mistral key is absent; it does not contact external services.
Environment variables use `MISTRAL_`, `POSTGRES_`, and `RUSTFS_` prefixes (see
`.env.example`). Nested `MISTRAL__API_KEY`-style variables are also accepted.

## CycloneDX SBOM

The full AI SBOM is generated from the environment created by `uv sync --frozen`
with `cyclonedx-bom` 9.0.2. That version does not read `uv.lock` directly, so the
frozen environment scan is intentional and includes runtime and development
dependencies. Use the repository-level scripts and see `../../sbom/README.md`.

## Podman

```bash
podman build -t protokollpal-ai .
podman run --rm -p 8000:8000 --env-file .env protokollpal-ai
```

The OCI-compatible image installs FFmpeg for later preprocessing and runs as
UID/GID 10001, not root. Pyannote is not a dependency.
