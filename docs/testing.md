# Testing with TDD, Testcontainers, and Podman

## Required local provider

Install Podman and the pinned Compose provider. With uv, install the provider in
an isolated tool environment:

```bash
uv tool install --python 3.14 podman-compose==1.6.0
export PODMAN_COMPOSE_PROVIDER=podman-compose
podman compose version
```

Start the rootless Podman socket if your system does not activate it automatically:

```bash
systemctl --user enable --now podman.socket
export DOCKER_HOST=unix://${XDG_RUNTIME_DIR}/podman/podman.sock
export TESTCONTAINERS_RYUK_DISABLED=true
```

Testcontainers must use this Podman socket. Do not silently switch to Docker. If
rootless Podman cannot create namespaces on a host, fix the host configuration
before running integration tests.

## Test levels

| Level | Command | Requires containers |
|---|---|---|
| Backend unit tests | `cd services/backend && mvn test` | No |
| Backend integration tests | `cd services/backend && mvn verify` | Yes, Testcontainers/Podman |
| Frontend checks | `cd frontend && npx --yes pnpm@12.30.1 test` | No |
| AI unit tests | `cd services/ai && uv run pytest -m 'not integration'` | No |
| AI integration tests | `cd services/ai && uv run pytest -m integration` | Yes, Testcontainers/Podman |
| Full AI suite | `cd services/ai && uv run pytest` | Yes, for integration-marked tests |
| Local stack | `podman compose up --build` | Yes, Podman Compose |
| Compose validation | `podman compose config --quiet` | No running containers |
| CI smoke helper unit tests | `uv run --no-project --with pytest==9.2.0 --with pyyaml==6.0.5 --with requests==2.34.2 --with beautifulsoup4==4.15.0 pytest -q scripts/tests` | No |
| Browser OIDC smoke | `python scripts/smoke_browser_login.py` with the dependencies below | Yes, running Compose stack |
| SBOM generation | `./scripts/sbom-ecosystem.sh`, `./scripts/sbom-images.sh`, `./scripts/sbom-merge.sh` | Podman for the image step |

## TDD workflow

1. Add or change a test and run it to observe the expected failure.
2. Implement the smallest production change that satisfies the test.
3. Run the test again and refactor while keeping it green.
4. Run the relevant unit and Testcontainers suites plus `podman compose config --quiet`.
5. Update the issue, roadmap, and ADR when behavior or architecture changes.

## Browser OIDC and token-relay smoke test

With the local stack running, execute from the repository root:

```bash
uv run --no-project \
  --with requests==2.34.2 \
  --with beautifulsoup4==4.15.0 \
  python scripts/smoke_browser_login.py
```

The script starts at the gateway, follows same-gateway OAuth2 start links and
the Keycloak authorization-code login form, retains cookies, and calls the
backend and AI `/api/*` routes. This tests the actual RefArch browser flow rather
than only direct-access-grant bearer tokens. It prints response JSON, never
access tokens or cookie values.

Keycloak marks localhost cookies `Secure` even on HTTP. The smoke client mirrors
trustworthy-loopback browser behavior only for loopback URLs; non-loopback HTTP
remains blocked by the standard cookie policy. No Keycloak security setting is
disabled. The session reapplies this policy to the per-request cookie jar created
by `requests`; helper tests cover a real loopback HTTP exchange containing both
regular and `Secure` cookies.

The demo realm's access-token lifetime is 300 seconds. To exercise refresh after
expiry explicitly, set `VERIFY_TOKEN_REFRESH_SECONDS=305` for the same command;
the script then waits and calls the backend route again. Default CI leaves this
variable unset, so a fresh-login success must not be reported as proof of
refresh-before-relay. Refresh remains production hardening work.

## Browser-equivalent upload smoke test

With the local stack running, execute from the repository root:

```bash
uv run --no-project \
  --with requests==2.34.2 \
  --with beautifulsoup4==4.15.0 \
  python scripts/smoke_browser_upload.py
```

This uses an HTTP client, not a GUI browser, against the real RefArch gateway,
Keycloak, backend, and RustFS. It proves the authorization-code login, backend
format registry, mandatory `XSRF-TOKEN`/`X-XSRF-TOKEN` exchange, upload intent,
allowed and rejected CORS preflights, direct presigned PUT, content-validated
completion, anonymous private-object denial, version-pinned overwrite behavior,
idempotent completion replay, and completed-upload abort rejection. Direct
storage calls use a dedicated session without gateway cookies. The script never
prints access tokens, session cookies, or presigned URLs.

## CI

CI installs Podman and `podman-compose` 1.6.0, starts a rootless Podman socket
for Testcontainers, and uses `podman compose` for image and stack validation.
Integration tests are not optional or silently skipped. The `containers` job
covers machine client routes, a fresh browser authorization-code login, and the
browser-equivalent gateway/RustFS upload flow with CSRF, restricted CORS,
private-object, and version-pinning checks. Startup is bounded to 180 seconds
because the pinned provider's dependency wait can otherwise block indefinitely;
failure output includes container health
status and logs. The independent `sbom` job generates and validates the full
CycloneDX aggregate.

## CycloneDX SBOM verification

Run all three steps from the repository root with the tools listed in
`sbom/README.md`:

```bash
./scripts/sbom-ecosystem.sh
./scripts/sbom-images.sh
./scripts/sbom-merge.sh
```

The merge step requires exactly ten ecosystem/image inputs and validates the
resulting CycloneDX 1.7 aggregate with CycloneDX CLI. CI uploads the aggregate
and its inputs as the `protokollpal-sbom` artifact. See `sbom/README.md` for
coverage and tool versions.
