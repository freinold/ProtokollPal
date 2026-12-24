# 7. Generate full CycloneDX SBOMs with supported tooling

Date: 2026-12-24

## Status

Accepted

## Context

ProtokollPal needs an inventory of direct and transitive software components, including development/build dependencies and OCI image contents. RefArch provides useful examples, but its frontend example omits dev and optional dependencies and uses the npm-specific CycloneDX generator. ProtokollPal uses pnpm, and the user requested full rather than runtime-only coverage. The reference request in `it-at-m/python-templates` issue #6 also requires direct and transitive dependencies with versions.

## Decision

Generate ecosystem and image documents with the newest specification supported by each tool, then merge them into the CycloneDX 1.7 aggregate at `sbom/protokollpal.cdx.json`. Upload the aggregate and all input documents as the `protokollpal-sbom` artifact; do not commit generated JSON.

Use these supported tools:

- `org.cyclonedx:cyclonedx-maven-plugin:2.9.3` with compile, provided, runtime, system, and test scopes for the backend. Version 2.9.3 supports input through CycloneDX 1.6, which CycloneDX CLI normalizes to the 1.7 aggregate. The dedicated `protokollpal-full-sbom` execution writes `target/application.cdx.json`; Spring Boot's separate default execution writes its runtime document under `target/classes/META-INF/sbom`.
- pnpm 12.30.1's native `pnpm sbom --lockfile-only` command for the frontend. This favors the complete cross-platform lockfile graph over host-store metadata and includes optional native packages for every locked platform. The installed `@cyclonedx/cyclonedx-npm` 7.0.1 runs `npm ls` and does not support pnpm's dependency tree, so it is not used.
- `cyclonedx-bom` 9.0.2 against the environment produced by `uv sync --frozen` for the AI service. This version has no uv-lock subcommand; the frozen environment represents the complete locked runtime and development graph. The Python runtime is included as a platform component.
- Syft 1.58.0 for the three application images and the RefArch Gateway, Keycloak, PostgreSQL, and RustFS images. Final-image scans include base OS packages and runtimes.
- CycloneDX CLI 0.33.1 to merge exactly ten required inputs, set explicit ProtokollPal 0.1.0/MIT root metadata, and validate the aggregate. Missing inputs, validation errors, or incorrect root metadata fail the job.

Tool downloads are version-pinned. Syft is checked against its published checksums, and the CycloneDX CLI binary has a pinned SHA-256.

## Consequences

- The inventory covers application, development/build, and infrastructure components instead of only production JVM or npm packages.
- CI performs additional image builds, pulls, and scans; this is intentional supply-chain verification work.
- Generated SBOMs can be large and are retained as CI artifacts rather than committed source files.
- GitHub Actions runner implementations remain pinned in the workflow and are not represented as ProtokollPal runtime components.
- Dependency or image upgrades require regenerating and reviewing the aggregate; a stale committed SBOM cannot satisfy this rule.

## References

- https://github.com/it-at-m/python-templates/issues/6
- https://github.com/CycloneDX/cyclonedx-maven-plugin
- https://github.com/CycloneDX/cyclonedx-python
- https://github.com/anchore/syft
- https://github.com/CycloneDX/cyclonedx-cli
