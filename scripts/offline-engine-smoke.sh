#!/usr/bin/env bash
# Package discovery only: no backend login, stack initialization or resource RPCs.
# Public checksum-pinned downloads, then an empty credential/network environment.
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
fetch https://github.com/pulumi/pulumi-github/releases/download/v6.6.0/pulumi-resource-github-v6.6.0-linux-amd64.tar.gz \
  .cache/offline-provider.tar.gz 15000000 d06bef2a56541c1402e9d84cc178f9038893ce29c5a523e4e5f6b3f51e321d13
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/bin" "$work/project" "$work/home"
tar -xzf .cache/offline-cli.tar.gz -C "$work/bin" --strip-components=1 pulumi/pulumi pulumi/pulumi-language-yaml
cp .cache/offline-provider.tar.gz "$work/provider.tar.gz"
cp Pulumi.yaml "$work/project/Pulumi.yaml"
mkdir -p "$work/project/scripts" "$work/project/.cache"
cp scripts/compile_repositories.py scripts/deployment.py scripts/provider_schema.py "$work/project/scripts/"
cp .cache/github-schema.json "$work/project/.cache/"
# Test-only interpreter: local Python 3.11/PyYAML, not production's hashed
# CPython 3.12 venv. The project still invokes exactly .venv/bin/python.
python3 -m venv --without-pip --system-site-packages "$work/project/.venv"
# Loopback only for engine/plugin RPC; namespaces must work, no network fallback.
timeout 60 unshare -Urn bash -c '
  set -euo pipefail
  ip link set lo up
  root="$1"
  cd "$root/project"
  run() {
    env -i HOME="$root/home" PATH="$root/bin:/usr/bin:/bin" \
      PULUMI_HOME="$root/home/.pulumi" PULUMI_SKIP_UPDATE_CHECK=true \
      PULUMI_DISABLE_AUTOMATIC_PLUGIN_ACQUISITION=true \
      "$root/bin/pulumi" "$@"
  }
  run version
  run plugin install resource github 6.6.0 --file "$root/provider.tar.gz" >"$root/plugin.log" 2>&1 || {
    echo "Offline provider installation failed" >&2; exit 1;
  }
  # Older upstream compiler loaders may log the whole program. Keep all output
  # temporary/private; emit only bounded fixed diagnostics, never those logs.
  run install --no-dependencies >"$root/discovery.log" 2>&1 || {
    echo "Native compiler package discovery failed" >&2; exit 1;
  }
  printf "%s" "invalid schema" > .cache/github-schema.json
  if run install --no-dependencies >"$root/negative.log" 2>&1; then
    echo "Native discovery bypassed failing compiler" >&2; exit 1
  fi
  grep -q "Repository YAML compilation failed" "$root/negative.log" || {
    echo "Missing native compiler failure witness" >&2; exit 1;
  }
  echo "Pinned native compiler discovery passed; corrupt-schema fixture rejected."
' bash "$work"
