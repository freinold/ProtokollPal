# 1. Use a monorepo and Podman Compose for initial delivery

Date: 2026-12-24

## Status

Accepted

## Context

ProtokollPal has several independently deployable services but is at the beginning of its lifecycle. Local Java and Maven installations are not guaranteed, and the user requires Podman Compose as the container provider.

## Decision

Keep the application frontend, backend, and AI service in one Git repository with separate service directories. Consume the existing RefArch gateway as a versioned container image rather than maintaining custom gateway code. Use Podman Compose as the first runnable environment and OCI-compatible container builds for application services.

## Consequences

- Service boundaries and ownership remain explicit without requiring multiple repositories.
- A single `podman compose` command starts the complete local environment.
- Cross-service changes can be reviewed together while each application service keeps its own build, tests, and OCI-compatible Dockerfile.
- Testcontainers uses the rootless Podman socket for real infrastructure tests.
- Kubernetes, Helm, Kafka, and a service mesh are deferred until operational requirements justify them.
