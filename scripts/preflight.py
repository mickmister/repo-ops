#!/usr/bin/env python3
"""Privileged runtime guard. Never print credentials or backend/stack values."""
import json
import os
import re
import sys
import subprocess
import urllib.parse
import urllib.request


def require(env, key):
    value = env.get(key, "")
    if not value.strip() or value != value.strip():
        raise ValueError(f"Missing or malformed {key}")
    return value


def check_identity(env, dispatch_only=False):
    for key, expected in {
        "GITHUB_REPOSITORY": "mickmister/repo-ops",
        "GITHUB_REPOSITORY_OWNER": "mickmister",
    }.items():
        if env.get(key) != expected:
            raise ValueError(f"Rejected {key}")
    events = ("workflow_dispatch",) if dispatch_only else ("push", "workflow_dispatch")
    if env.get("GITHUB_EVENT_NAME") not in events:
        raise ValueError("Rejected event")
    branch_ref(env)
    if env.get("GITHUB_EVENT_NAME") == "push":
        if env.get("EVENT_DELETED") != "false":
            raise ValueError("Rejected deleted or malformed push")
    elif env.get("EVENT_DELETED") != "null":
        raise ValueError("Rejected dispatch payload")
    if env.get("GITHUB_API_URL") != "https://api.github.com":
        raise ValueError("Rejected API endpoint")
    if not re.fullmatch(r"[0-9a-f]{40}", require(env, "GITHUB_SHA")):
        raise ValueError("Invalid commit SHA")
    require(env, "GH_READ_TOKEN")


def check_storage(env):
    account = require(env, "R2_ACCOUNT_ID")
    if not re.fullmatch(r"[0-9a-f]{32}", account):
        raise ValueError("Invalid R2 account ID")
    raw = require(env, "PULUMI_BACKEND_URL")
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
    if require(env, "AWS_REGION") != "auto":
        raise ValueError("R2 requires region auto")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", require(env, "PULUMI_STACK")):
        raise ValueError("Use an unqualified DIY stack name")
    for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "PULUMI_CONFIG_PASSPHRASE"):
        require(env, key)


# Fixed reviewed push boundary, not a runtime switch or configurable input.
APPLY_PUSH_REF = "refs/heads/repo-ops-r2-agent"
APPLY_PUSH_BEFORE = "528208a935edc8075640dd76ec94572fc8e289a2"


def expected_command(env):
    selected_push = (
        env.get("GITHUB_REF") == APPLY_PUSH_REF and
        env.get("GITHUB_EVENT_NAME") == "push" and
        env.get("EVENT_BEFORE") == APPLY_PUSH_BEFORE and
        env.get("EVENT_FORCED") == "false"
    )
    return "up" if env.get("GITHUB_REF") == "refs/heads/main" or selected_push else "preview"


def check_inputs(env):
    check_identity(env)
    expected = expected_command(env)
    if env.get("PULUMI_COMMAND") != expected:
        raise ValueError("Rejected branch/command combination")
    check_storage(env)
    require(env, "GITHUB_TOKEN")


def branch_ref(env):
    ref = env.get("GITHUB_REF", "")
    if not ref.startswith("refs/heads/"):
        raise ValueError("Rejected ref")
    # Use Git's ref rules, not an ASCII approximation. No shell or branch option.
    if subprocess.run(["git", "check-ref-format", ref], capture_output=True).returncode:
        raise ValueError("Rejected branch ref")
    return ref


def branch_url(env):
    ref = branch_ref(env)
    # The singular ref endpoint returns one exact ref, not matching-refs results.
    return ("https://api.github.com/repos/mickmister/repo-ops/git/ref/" +
            urllib.parse.quote(ref.removeprefix("refs/"), safe="/"))


def check_head(env, fetch, validate_inputs=check_inputs):
    validate_inputs(env)
    data = fetch(branch_url(env))
    if (not isinstance(data, dict) or data.get("ref") != env["GITHUB_REF"] or
            data.get("object", {}).get("type") != "commit" or
            data.get("object", {}).get("sha") != env["GITHUB_SHA"]):
        raise ValueError("Rejected missing or stale branch head")


def fetch_head(env, url):
    request = urllib.request.Request(
        url,
        headers={"Authorization": "Bearer " + env["GH_READ_TOKEN"],
                 "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def main():
    try:
        check_head(os.environ, lambda url: fetch_head(os.environ, url))
    except Exception:
        # HTTP errors and SDK errors can include sensitive URLs; keep logs generic.
        print("Preflight rejected identity, inputs, API response, or stale SHA. No Pulumi operation.", file=sys.stderr)
        return 1
    print("Preflight passed for the approved current branch commit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
