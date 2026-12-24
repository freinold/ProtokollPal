#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
OUT="$ROOT/sbom"
mkdir -p "$OUT"

mvn -B -Dmaven.test.skip=true -f "$ROOT/services/backend/pom.xml" package
cp "$ROOT/services/backend/target/application.cdx.json" "$OUT/backend.cdx.json"

# pnpm's native generator includes production, development, optional, and peer
# dependencies unless an exclusion flag is supplied. Lockfile-only mode keeps
# optional packages for every locked platform, not only the current host.
pnpm --dir "$ROOT/frontend" install --frozen-lockfile
mkdir -p "$ROOT/frontend/dist"
pnpm --dir "$ROOT/frontend" sbom \
  --lockfile-only \
  --sbom-format cyclonedx \
  --sbom-spec-version 1.7 \
  --sbom-type application \
  --optional \
  --out "$ROOT/frontend/dist/application.cdx.json"
cp "$ROOT/frontend/dist/application.cdx.json" "$OUT/frontend.cdx.json"

# cyclonedx-bom 9.0.2 scans environments, not uv.lock directly. The frozen sync
# ensures that this environment exactly represents the locked dependency graph,
# including the development group and all transitive dependencies.
uv --directory "$ROOT/services/ai" sync --frozen
uv --directory "$ROOT/services/ai" run --frozen --no-sync \
  cyclonedx-py environment "$ROOT/services/ai/.venv/bin/python" \
  --pyproject "$ROOT/services/ai/pyproject.toml" \
  --sv 1.7 \
  --add-python-runtime \
  --output-reproducible \
  --validate \
  --of JSON \
  -o "$OUT/ai.cdx.json"
