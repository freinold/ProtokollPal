#!/usr/bin/env bash
set -euo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
OUT="$ROOT/sbom"
AGGREGATE="$OUT/protokollpal.cdx.json"

inputs=(
  "$OUT/backend.cdx.json"
  "$OUT/frontend.cdx.json"
  "$OUT/ai.cdx.json"
  "$OUT/images/backend.cdx.json"
  "$OUT/images/frontend.cdx.json"
  "$OUT/images/ai.cdx.json"
  "$OUT/images/gateway.cdx.json"
  "$OUT/images/keycloak.cdx.json"
  "$OUT/images/postgres.cdx.json"
  "$OUT/images/rustfs.cdx.json"
)

for input in "${inputs[@]}"; do
  if [[ ! -s "$input" ]]; then
    echo "Required SBOM input is missing or empty: $input" >&2
    exit 1
  fi
done

cyclonedx merge \
  --input-files "${inputs[@]}" \
  --output-file "$AGGREGATE" \
  --output-format json \
  --output-version v1_7 \
  --group io.github.freinold.protokollpal \
  --name ProtokollPal \
  --version 0.1.0

jq '.metadata.component.licenses = [{ "license": { "id": "MIT" } }]' \
  "$AGGREGATE" > "$OUT/.protokollpal.cdx.json.tmp"
mv "$OUT/.protokollpal.cdx.json.tmp" "$AGGREGATE"

cyclonedx validate \
  --input-file "$AGGREGATE" \
  --input-format json \
  --input-version v1_7 \
  --fail-on-errors
jq -e '
  .bomFormat == "CycloneDX"
  and .specVersion == "1.7"
  and (.components | length > 0)
  and .metadata.component.group == "io.github.freinold.protokollpal"
  and .metadata.component.name == "ProtokollPal"
  and .metadata.component.version == "0.1.0"
  and .metadata.component.licenses[0].license.id == "MIT"
' "$AGGREGATE" >/dev/null
jq '{specVersion, componentCount: (.components | length), serviceCount: (.services // [] | length)}' \
  "$AGGREGATE"
