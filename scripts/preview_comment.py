#!/usr/bin/env python3
"""Publish only explicitly sanitized preview text. Never log API bodies or output."""
import base64
from contextlib import contextmanager
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request

import preflight

API = "https://api.github.com/repos/mickmister/repo-ops"
MARKER = "<!-- repo-ops-preview:v1 -->"
BOT = "github-actions[bot]"
CREDENTIAL_KEYS = (
    "GH_COMMENT_TOKEN", "REDACT_REPO_OPS_PAT", "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY", "PULUMI_CONFIG_PASSPHRASE",
)
SECRET_KEYS = CREDENTIAL_KEYS + ("PULUMI_BACKEND_URL", "PULUMI_STACK", "R2_ACCOUNT_ID")
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
STAMP = re.compile(r"<!-- repo-ops-run:(\d+):(\d+) -->")
WITHHELD = "Preview details withheld because explicit redaction failed. Resource counts: unavailable."


MAX_INPUT = 2 * 1024 * 1024  # JSON characters, before decoding; never accept a partial diff.


def read_output(stream):
    data = stream.read(MAX_INPUT + 1)
    if len(data) > MAX_INPUT:
        return "", "Preview output exceeded the reporter input limit; diff and counts are unavailable. See the workflow run."
    value = json.loads(data)
    if not isinstance(value, str):
        raise ValueError("Expected JSON string")
    return value, ""


def secret_pattern(env, credentials_only=False):
    keys = CREDENTIAL_KEYS if credentials_only else SECRET_KEYS
    values = {env[key] for key in keys if env.get(key)}
    backend = urllib.parse.urlsplit("" if credentials_only else env.get("PULUMI_BACKEND_URL", ""))
    # Backend location and components are private even when not credentials.
    values.update((backend.netloc, backend.path, backend.path.strip("/")))
    values.update(backend.path.strip("/").split("/"))
    values.update(v for k, v in urllib.parse.parse_qsl(backend.query) if k == "endpoint")
    variants = set()
    for value in values:
        variants.add(value)
        variants.add(value.replace("\r\n", "\n"))
        for ascii_only in (True, False):
            variants.add(json.dumps(value, ensure_ascii=ascii_only)[1:-1])
        for encoded in (urllib.parse.quote(value, safe=""),
                        urllib.parse.quote(value, safe="/:"), urllib.parse.quote_plus(value)):
            variants.add(encoded)
            variants.add(re.sub(r"%[0-9A-F]{2}", lambda m: m[0].lower(), encoded))
        for encode in (base64.b64encode, base64.urlsafe_b64encode):
            encoded = encode(value.encode()).decode()
            variants.update((encoded, encoded.rstrip("=")))
    # Escaped forms can already occur in stdout, or be assembled by formatting.
    variants.update(html.escape(v) for v in tuple(variants))
    return re.compile("|".join(re.escape(v) for v in sorted(variants, key=lambda v: (-len(v), v)) if v))


def redactor(env):
    if any(not env.get(key) for key in SECRET_KEYS):
        raise ValueError("Missing redaction input")
    backend = urllib.parse.urlsplit(env["PULUMI_BACKEND_URL"])
    if backend.scheme != "s3" or not backend.netloc or not backend.path.strip("/"):
        raise ValueError("Invalid redaction input")
    pattern = secret_pattern(env)
    # Lookahead examines EVERY original start, even inside an earlier match.
    # Longest-first alternatives select the largest span at a shared start;
    # shorter matches there are contained and cannot enlarge the union.
    starts = re.compile("(?=(" + pattern.pattern + "))")

    def redact(text):
        spans = []
        for match in starts.finditer(text):
            start, end = match.span(1)
            if spans and start < spans[-1][1]:
                spans[-1] = (spans[-1][0], max(spans[-1][1], end))
            else:
                spans.append((start, end))
        # Replace only after collecting/merging spans from the original text.
        parts, previous = [], 0
        for start, end in spans:
            parts.extend((text[previous:start], "[REDACTED]"))
            previous = end
        parts.append(text[previous:])
        return "".join(parts)

    return redact


def assert_safe(body, env):
    # Only the exact leading generated header contains authorized public facts.
    # Never remove matching strings elsewhere: repeated headers are payload.
    prefix = header(env)
    if not body.startswith(prefix):
        raise ValueError("Invalid formatted header")
    payload = body[len(prefix):]
    for text, pattern in ((body, secret_pattern(env, credentials_only=True)),
                          (payload, secret_pattern(env))):
        if pattern.search(text) or pattern.search(html.unescape(text)):
            raise ValueError("Unsafe formatted body")


def resource_counts(text):
    match = re.search(r"(?m)^\s*Resources:\s*\n((?:[ \t]+[^\n]+\n?)+)", text)
    if not match:
        return "Unavailable."
    lines = [line.strip() for line in match[1].splitlines()]
    counts = [line for line in lines if re.fullmatch(
        r"(?:[+~*\-]|\+-|-\+)?\s*\d+ (?:to (?:create|update|delete|replace|import)|unchanged|changes)(?:[.,])?", line)]
    return "; ".join(counts) if counts else "Unavailable."


def header(env):
    run, attempt = int(env["GITHUB_RUN_ID"]), int(env["GITHUB_RUN_ATTEMPT"])
    if run <= 0 or attempt <= 0 or env["PREVIEW_OUTCOME"] not in ("success", "failure"):
        raise ValueError("Invalid result")
    return (f"{MARKER}\n<!-- repo-ops-run:{run}:{attempt} -->\n"
              f"### Pulumi preview: {env['PREVIEW_OUTCOME']}\n\n"
              f"Commit: `{env['GITHUB_SHA']}`\n\n"
              f"[Workflow run](https://github.com/mickmister/repo-ops/actions/runs/{run}/attempts/{attempt})\n\n")


def render(env):
    prefix = header(env)
    try:
        redact = redactor(env)
        text = ANSI.sub("", env.get("PREVIEW_OUTPUT", ""))
        text = redact(text)
        text = "".join(c for c in text if c in "\n\t" or ord(c) >= 32)
        text = redact(text)  # Control removal must not assemble an unredacted value.
        counts = resource_counts(text)
        if not text.strip():
            text = env.get("PREVIEW_UNAVAILABLE") or "Preview output is unavailable. The action does not always capture failed previews. See the workflow run."
        # Bound escaped UTF-8 bytes, not characters, below GitHub's body limit.
        low, high = 0, min(len(text), 56000)
        while low < high:
            mid = (low + high + 1) // 2
            if len(html.escape(text[:mid]).encode()) <= 56000:
                low = mid
            else:
                high = mid - 1
        omitted = low < len(text)
        text = text[:low]
        body = (prefix + f"Resource counts: {html.escape(counts[:1000])}\n\n"
                "Known credentials and backend values are explicitly redacted. Stack outputs are suppressed.\n\n"
                "<pre>" + html.escape(text) + "</pre>\n")
        if omitted:
            body += "\nPreview text was truncated to fit the comment. See the workflow run for the remaining log.\n"
        assert_safe(body, env)
        return body
    except Exception:
        # Never fall back to unsanitized text, including in exceptions or logs.
        print("Preview comment stage failed: redaction.", file=sys.stderr)
        return prefix + WITHHELD + "\n"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        raise ValueError("API redirect rejected")


class GitHub:
    def __init__(self, token):
        self.token = token

    def __call__(self, method, url, body=None):
        if not url.startswith(API + "/"):
            raise ValueError("Rejected API destination")
        request = urllib.request.Request(url, method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": "Bearer " + self.token,
                     "Accept": "application/vnd.github+json",
                     "Content-Type": "application/json", "X-GitHub-Api-Version": "2022-11-28"})
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=20) as response:
            return json.load(response)


def pages(api, url):
    separator = "&" if "?" in url else "?"
    for page in range(1, 101):
        items = api("GET", f"{url}{separator}per_page=100&page={page}")
        if not isinstance(items, list):
            raise ValueError("Invalid list")
        yield from items
        if len(items) < 100:
            return
    raise ValueError("Pagination limit exceeded")


def current_pr(pr, env):
    return (pr.get("state") == "open" and
            pr.get("base", {}).get("repo", {}).get("full_name") == env["GITHUB_REPOSITORY"] and
            pr.get("head", {}).get("repo", {}).get("full_name") == env["GITHUB_REPOSITORY"] and
            pr.get("head", {}).get("ref") == env["GITHUB_REF"].removeprefix("refs/heads/") and
            pr.get("head", {}).get("sha") == env["GITHUB_SHA"])


@contextmanager
def stage(label):
    # Call sites supply only fixed labels. Never print exception text or API data.
    try:
        yield
    except Exception:
        print(f"Preview comment stage failed: {label}.", file=sys.stderr)
        raise


def publish(env, api):
    with stage("identity"):
        identity = dict(env, GH_READ_TOKEN=env.get("GH_COMMENT_TOKEN", ""))
        preflight.check_identity(identity)
        if env["GITHUB_REF"] == "refs/heads/main":
            raise ValueError("Not a preview")
        header(env)  # Validate run identity/outcome before rendering.
    with stage("redaction"):
        body = render(env)
        assert_safe(body, env)  # Even the withheld notice must pass before API use.
    with stage("pr-lookup"):
        query = urllib.parse.urlencode({"state": "open", "head": "mickmister:" + env["GITHUB_REF"][11:]})
        prs = list(pages(api, API + "/pulls?" + query))
        matches = [pr for pr in prs if current_pr(pr, env)]
        if not matches:
            return "No matching current open PR. No comment posted."
        if len(matches) != 1:
            raise ValueError("Ambiguous PR")
        number = int(matches[0]["number"])
    with stage("comments"):
        comments = [c for c in pages(api, f"{API}/issues/{number}/comments")
                    if c.get("user", {}).get("login") == BOT and c.get("user", {}).get("type") == "Bot"
                    and c.get("body", "").startswith(MARKER + "\n")]
        stamp = (int(env["GITHUB_RUN_ID"]), int(env["GITHUB_RUN_ATTEMPT"]))
        for comment in comments:
            previous = STAMP.search(comment["body"])
            if not previous:
                raise ValueError("Missing run identity")
            if tuple(map(int, previous.groups())) > stamp:
                return "A newer preview comment exists. No comment posted."
    # Reread both branch and PR immediately before writing. Shared workflow
    # concurrency serializes reporters, including reruns for the same commit.
    with stage("head"):
        preflight.check_head(identity, lambda url: api("GET", url), preflight.check_identity)
        if not current_pr(api("GET", f"{API}/pulls/{number}"), env):
            return "PR changed or closed. No comment posted."
    with stage("publication"):
        if comments:
            comment_id = int(max(comments, key=lambda c: int(c["id"]))["id"])
            api("PATCH", f"{API}/issues/comments/{comment_id}", {"body": body})
        else:
            api("POST", f"{API}/issues/{number}/comments", {"body": body})
    if WITHHELD in body:
        raise ValueError("Redaction failed; safe notice posted")
    return "Redacted preview comment published."


def main():
    try:
        with stage("input"):
            output, unavailable = read_output(sys.stdin)
            env = dict(os.environ, PREVIEW_OUTPUT=output, PREVIEW_UNAVAILABLE=unavailable)
        with stage("identity"):
            api = GitHub(env["GH_COMMENT_TOKEN"])
        print(publish(env, api))
        return 0
    except Exception:
        print("Preview comment failed. No raw output or API error details were logged.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
