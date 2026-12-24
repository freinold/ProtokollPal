# CycloneDX SBOMs

CI generates and validates a CycloneDX 1.7 aggregate at
`sbom/protokollpal.cdx.json` and uploads it together with the ecosystem and
image documents as the `protokollpal-sbom` workflow artifact. Generated JSON
files are git-ignored so a stale SBOM is never committed. Input documents use
the newest specification supported by each generator. Maven plugin 2.9.3 emits
CycloneDX 1.6; CycloneDX CLI normalizes that input to the 1.7 aggregate during
merge, which is covered by a local conversion/validation test.

## Coverage

The aggregate requires all of these inputs; the merge script fails if any is
missing:

- Backend Maven compile, provided, runtime, system, and test dependencies,
  including transitive dependencies, from `cyclonedx-maven-plugin` 2.9.3.
- Frontend production, development, optional, and peer dependencies from
  `pnpm-lock.yaml`, using pnpm 12.30.1's native `pnpm sbom --lockfile-only`
  generator. Lockfile-only mode intentionally favors the complete cross-platform
  graph over host-store metadata: it includes optional native packages for all
  locked platforms rather than only those installed on the CI host. The installed
  `@cyclonedx/cyclonedx-npm` 7.0.1 only supports npm's dependency tree, so it is
  not used. This full build SBOM does not omit dev or optional dependencies.
- AI runtime and development dependencies from the environment created by
  `uv sync --frozen`, using `cyclonedx-bom` 9.0.2. Version 9.0.2 does not read
  `uv.lock` directly, so scanning the frozen environment is intentional. The
  Python runtime is included as a platform component.
- Syft 1.58.0 documents for the backend, frontend, and AI OCI images and for
  RefArch Gateway 1.10.2, Keycloak 26.8.4, PostgreSQL 19-alpine, and RustFS
  1.1.0. Image scans include base-image OS packages, runtimes, and application
  files detected by Syft.

CycloneDX CLI 0.33.1 merges the documents and validates the aggregate. The
merge sets an explicit ProtokollPal 0.1.0 root in group
`io.github.freinold.protokollpal` with an MIT license; validation rejects
incorrect root metadata. Frontend, backend, and AI package manifests also
declare MIT. This covers ProtokollPal's application, build/development, and
infrastructure components; GitHub Actions runner implementations remain pinned
in the workflow rather than being represented as ProtokollPal runtime components.

## Reproduce locally

Install Java 25 and Maven, Node 26 with pnpm 12.30.1, Python 3.14 with uv
0.14.0, Podman, Syft 1.58.0, CycloneDX CLI 0.33.1, and jq. Then run:

```bash
./scripts/sbom-ecosystem.sh
./scripts/sbom-images.sh
./scripts/sbom-merge.sh
```

The image script uses Podman only; it does not fall back to Docker. Image
archives are temporary and are deleted after scanning.
