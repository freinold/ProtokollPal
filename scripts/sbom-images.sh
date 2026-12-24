#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
OUT="$ROOT/sbom/images"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$OUT"

application_images=(
  'backend|localhost/protokollpal/backend:sbom|services/backend'
  'frontend|localhost/protokollpal/frontend:sbom|frontend'
  'ai|localhost/protokollpal/ai:sbom|services/ai'
)
infrastructure_images=(
  'gateway|ghcr.io/it-at-m/refarch/refarch-gateway:1.10.2'
  'keycloak|quay.io/keycloak/keycloak:26.8.4'
  'postgres|docker.io/library/postgres:19-alpine'
  'rustfs|docker.io/rustfs/rustfs:1.1.0'
)

for specification in "${application_images[@]}"; do
  IFS='|' read -r name image context <<<"$specification"
  podman build --tag "$image" --file "$ROOT/$context/Dockerfile" "$ROOT/$context"
  podman save --format oci-archive -o "$WORK/$name.tar" "$image"
  syft "oci-archive:$WORK/$name.tar" -o "cyclonedx-json=$OUT/$name.cdx.json"
done

for specification in "${infrastructure_images[@]}"; do
  IFS='|' read -r name image <<<"$specification"
  podman pull "$image"
  podman save --format oci-archive -o "$WORK/$name.tar" "$image"
  syft "oci-archive:$WORK/$name.tar" -o "cyclonedx-json=$OUT/$name.cdx.json"
done
