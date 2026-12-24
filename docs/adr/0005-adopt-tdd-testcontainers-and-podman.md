# 5. Adopt TDD, Testcontainers, and Podman Compose

Date: 2026-12-24

## Status

Accepted

## Context

The user declared test-driven development part of the project constitution and requires Testcontainers for testing and Podman Compose as the container provider.

## Decision

Make `CONSTITUTION.md` binding for contributions. Write behavior tests before implementation, use Testcontainers for real infrastructure/integration tests, and use Podman Compose for local and CI container workflows. Configure Testcontainers with the rootless Podman socket and disable Ryuk as required for rootless Podman.

Backend integration tests run through Maven Failsafe (`*IT`) during `mvn verify`; fast unit tests remain in `mvn test`. Python integration tests carry the `integration` pytest marker and can be selected separately from unit tests.

## Consequences

- Infrastructure behavior is tested against real containers rather than H2 or infrastructure mocks.
- Integration tests fail explicitly when Podman is unavailable instead of silently skipping.
- Contributors must install and configure Podman, `podman-compose`, and the rootless socket.
- CI installs the same provider tooling and runs the integration suites.
- Dockerfiles remain OCI-compatible, but Docker is not the project's container provider.
