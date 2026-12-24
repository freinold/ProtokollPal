# ProtokollPal frontend

Vue 3, TypeScript, Vite, and standard Vuetify 3 application. The upload view loads the backend format registry, handles RefArch CSRF, uploads directly to presigned RustFS URLs with progress, and resumes saved single or multipart sessions. Transcription and editing views remain scaffolded for later phases.

## Requirements

- Node.js 26 (`.nvmrc` contains `26`; verified with Node.js 26.15.1)
- pnpm 12.30.1. Node.js 26 does not bundle Corepack, so these commands use `npx` and require no global pnpm installation.

## Commands

```sh
npx --yes pnpm@12.30.1 install       # Install dependencies
npx --yes pnpm@12.30.1 dev           # Start the Vite development server
npx --yes pnpm@12.30.1 test          # Run Vitest smoke tests
npx --yes pnpm@12.30.1 lint          # Run ESLint
npx --yes pnpm@12.30.1 format:check  # Check Prettier formatting
npx --yes pnpm@12.30.1 build         # Type-check and create the production build
npx --yes pnpm@12.30.1 preview       # Preview the production build locally
```

## CycloneDX SBOM

pnpm 12.30.1 generates the full frontend SBOM natively, including production,
development, optional, and peer dependencies. Lockfile-only mode includes
optional native packages for every locked platform, not only the current host:

```sh
mkdir -p dist
npx --yes pnpm@12.30.1 sbom \
  --lockfile-only \
  --sbom-format cyclonedx \
  --sbom-spec-version 1.7 \
  --sbom-type application \
  --optional \
  --out dist/application.cdx.json
```

The repository-level SBOM scripts merge this with the other ecosystem and OCI
image documents; see `../sbom/README.md`.

## Podman-based development

On a host without Node.js 26, install dependencies and start the development server in a disposable Node.js 26 container:

```sh
podman run --rm -it --user "$(id -u):$(id -g)" \
  -e HOME=/tmp -e npm_config_cache=/tmp/npm-cache \
  -v "$PWD":/app -w /app -p 5173:5173 docker.io/library/node:26.15.1-alpine \
  sh -c 'npx --yes pnpm@12.30.1 install && npx --yes pnpm@12.30.1 dev --host 0.0.0.0'
```

## Production image

```sh
podman build -t protokollpal-frontend .
podman run --rm -p 8080:80 protokollpal-frontend
curl http://localhost:8080/health
```

nginx serves the static SPA with an `index.html` fallback for client-side routes. The health endpoint returns `ok` at `/health`.
