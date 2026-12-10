#!/usr/bin/env bash
# Optional Linux smoke test: public downloads, then NO external networking or real credentials.
# Requires curl, tar, sha256sum, timeout, unshare (user/net namespaces), ip, bash.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .cache
fetch() {
  local url="$1" path="$2" max="$3" hash="$4"
  if ! printf '%s  %s\n' "$hash" "$path" | sha256sum -c - >/dev/null 2>&1; then
    curl --fail --silent --show-error --location --max-time 90 --max-filesize "$max" "$url" -o "$path"
  fi
  printf '%s  %s\n' "$hash" "$path" | sha256sum -c -
}
fetch https://github.com/pulumi/pulumi/releases/download/v3.153.1/pulumi-v3.153.1-linux-x64.tar.gz \
  .cache/offline-cli.tar.gz 100000000 515ad3482823ea2c3d25b7e9b5e6c700c5cb519337405e4b3fc9cce811bf7705
# Provider release published SHA1 97f59ae98af0265ffc23ecc794dbafa590560af1;
# this stronger local SHA256 was computed after matching that published digest.
fetch https://github.com/pulumi/pulumi-github/releases/download/v6.6.0/pulumi-resource-github-v6.6.0-linux-amd64.tar.gz \
  .cache/offline-provider.tar.gz 15000000 d06bef2a56541c1402e9d84cc178f9038893ce29c5a523e4e5f6b3f51e321d13
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/bin" "$work/project" "$work/home" "$work/state"
tar -xzf .cache/offline-cli.tar.gz -C "$work/bin" --strip-components=1 pulumi/pulumi pulumi/pulumi-language-yaml
cp .cache/offline-provider.tar.gz "$work/provider.tar.gz"
cp Pulumi.yaml "$work/project/Pulumi.yaml"
# Deliberately restricted to the inert root. Do not use a real adopted program here.
python3 - <<'PY'
from pathlib import Path
expected = '''name: repo-ops
runtime: yaml
description: Explicitly adopted personal repositories; initially provider-only.
resources:
  github:
    type: pulumi:providers:github
    options:
      version: 6.6.0
    properties:
      owner: mickmister
'''
if Path('Pulumi.yaml').read_text() != expected:
    raise SystemExit('Smoke test only supports the original provider-only root, not adopted resources')
PY
# env -i prevents inherited AWS/GitHub/Pulumi credentials. Network namespace has
# loopback only for engine/plugin RPC, no external interface or default route.
# If namespaces are unavailable the command fails; it never falls back to networking.
timeout 60 unshare -Urn bash -c '
  set -euo pipefail
  ip link set lo up
  root="$1"
  cd "$root/project"
  run() {
    env -i HOME="$root/home" PATH="$root/bin:/usr/bin:/bin" \
      PULUMI_HOME="$root/home/.pulumi" PULUMI_SKIP_UPDATE_CHECK=true \
      PULUMI_DISABLE_AUTOMATIC_PLUGIN_ACQUISITION=true \
      PULUMI_CONFIG_PASSPHRASE=offline-test-only GITHUB_TOKEN=not-a-real-token \
      GITHUB_OWNER=mickmister "$root/bin/pulumi" "$@"
  }
  run version
  run plugin install resource github 6.6.0 --file "$root/provider.tar.gz"
  run login "file://$root/state"
  run stack init offline --secrets-provider passphrase --non-interactive
  run preview --stack offline --non-interactive
' bash "$work"
