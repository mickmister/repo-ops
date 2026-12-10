#!/usr/bin/env python3
"""Privileged runtime guard. Never print credentials or backend/stack values."""
import json
import os
import re
import sys
import urllib.parse
import urllib.request


def check_inputs(env):
    def require(key):
        value = env.get(key, "")
        if not value.strip() or value != value.strip():
            raise ValueError(f"Missing or malformed {key}")
        return value

    for key, expected in {
        "GITHUB_REPOSITORY": "mickmister/repo-ops",
        "GITHUB_REPOSITORY_OWNER": "mickmister",
        "GITHUB_REF": "refs/heads/main",
        "REPO_OPS_ENABLED": "true",
    }.items():
        if env.get(key) != expected:
            raise ValueError(f"Rejected {key}")
    if env.get("GITHUB_EVENT_NAME") not in ("push", "workflow_dispatch"):
        raise ValueError("Rejected event")
    if env.get("GITHUB_API_URL") != "https://api.github.com":
        raise ValueError("Rejected API endpoint")
    if not re.fullmatch(r"[0-9a-f]{40}", require("GITHUB_SHA")):
        raise ValueError("Invalid commit SHA")
    account = require("R2_ACCOUNT_ID")
    if not re.fullmatch(r"[0-9a-f]{32}", account):
        raise ValueError("Invalid R2 account ID")
    raw = require("PULUMI_BACKEND_URL")
    # Reject normalization by urlsplit (controls/whitespace), escaped paths,
    # ports, userinfo and ambiguous bucket/prefix spellings before parsing.
    if not re.fullmatch(
        r"s3://[a-z0-9][a-z0-9-]{1,61}[a-z0-9]/"
        r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*\?[^\s#]+", raw, flags=re.ASCII
    ):
        raise ValueError("Use an explicit R2 bucket/private-prefix URL")
    url = urllib.parse.urlsplit(raw)
    if url.netloc.startswith("xn--") or url.netloc.endswith(("-s3alias", "--ol-s3")):
        raise ValueError("Invalid bucket name")
    pairs = urllib.parse.parse_qsl(url.query, keep_blank_values=True, strict_parsing=True)
    expected = {
        "region": "auto",
        "endpoint": f"https://{account}.r2.cloudflarestorage.com",
        # go-cloud v0.37.0 defaults to SDK v1; this is its actual option name.
        "s3ForcePathStyle": "true",
    }
    if len(pairs) != len(expected) or dict(pairs) != expected:
        raise ValueError("Use only the required R2 endpoint, region and path-style parameters")
    # Only literal parameter names/values or standard percent-encoding of the
    # endpoint are accepted. No encoded keys, double decoding or URL confusion.
    for part in url.query.split("&"):
        key, value = part.split("=", 1)
        if key not in expected or value not in (
            expected[key], urllib.parse.quote(expected[key], safe="")
        ):
            raise ValueError("Noncanonical backend query encoding")
    if require("AWS_REGION") != "auto":
        raise ValueError("R2 requires region auto")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", require("PULUMI_STACK")):
        raise ValueError("Use an existing, unqualified DIY stack name")
    for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
                "PULUMI_CONFIG_PASSPHRASE", "GITHUB_TOKEN", "GH_READ_TOKEN"):
        require(key)


def check_main(env, fetch):
    check_inputs(env)
    data = fetch()
    if data.get("sha") != env["GITHUB_SHA"]:
        raise ValueError("Stale run: reviewed SHA is no longer current main; start a new run")


def main():
    def fetch():
        request = urllib.request.Request(
            "https://api.github.com/repos/mickmister/repo-ops/git/ref/heads/main",
            headers={"Authorization": "Bearer " + os.environ["GH_READ_TOKEN"],
                     "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.load(response)["object"]
    try:
        check_main(os.environ, fetch)
    except Exception:
        # HTTP errors and SDK errors can include sensitive URLs; keep logs generic.
        print("Preflight rejected identity, inputs, API response, or stale SHA. No apply.", file=sys.stderr)
        return 1
    print("Preflight passed for the approved current main commit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
