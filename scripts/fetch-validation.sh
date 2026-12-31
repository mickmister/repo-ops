#!/usr/bin/env bash
# Public, unauthenticated, bounded downloads; no provider execution.
set -euo pipefail
cd "$(dirname "$0")/.."
case "${1:-}" in
  ''|--schema-only) ;;
  *) printf '%s\n' 'Unsupported fetch mode' >&2; exit 1 ;;
esac
mkdir -p .cache
curl --fail --silent --show-error --location --max-time 45 --max-filesize 2000000 \
  https://raw.githubusercontent.com/pulumi/pulumi-github/v6.6.0/provider/cmd/pulumi-resource-github/schema.json \
  -o .cache/github-schema.json
printf '%s\n' '85f5eeb018214e5253adf1d48e4508044ae8324cc83243b77a593c6134ca4d73  .cache/github-schema.json' | sha256sum -c -
if [[ "${1:-}" == --schema-only ]]; then exit 0; fi
curl --fail --silent --show-error --location --max-time 60 --max-filesize 10000000 \
  https://github.com/rhysd/actionlint/releases/download/v1.7.7/actionlint_1.7.7_linux_amd64.tar.gz \
  -o .cache/actionlint.tar.gz
printf '%s\n' '023070a287cd8cccd71515fedc843f1985bf96c436b7effaecce67290e7e0757  .cache/actionlint.tar.gz' | sha256sum -c -
tar -xzf .cache/actionlint.tar.gz -C .cache actionlint
