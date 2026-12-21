import config_fixture
import base64
import contextlib
import io
import json
import html
import subprocess
from pathlib import Path
import sys
import unittest
from unittest.mock import patch, MagicMock
from urllib.parse import quote, quote_plus, urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import preview_comment as report


def environment():
    return dict(GITHUB_REPOSITORY="fork-owner/control-plane", GITHUB_REPOSITORY_OWNER="fork-owner",
        GITHUB_REF="refs/heads/topic/新#100%", GITHUB_SHA="a" * 40,
        GITHUB_EVENT_NAME="push", EVENT_DELETED="false", GITHUB_API_URL="https://api.github.com",
        GITHUB_RUN_ID="123", GITHUB_RUN_ATTEMPT="1", GH_COMMENT_TOKEN="workflow-token-xyz",
        REDACT_REPO_OPS_PAT="owner-token-xyz", PULUMI_BACKEND_URL=(
            "s3://private-bucket/private-prefix/repo-state?region=auto&endpoint="
            "https%3A%2F%2Fprivate-account.r2.cloudflarestorage.com&s3ForcePathStyle=true"),
        PULUMI_STACK="private-stack", R2_ACCOUNT_ID="private-account",
        AWS_ACCESS_KEY_ID="access-key-xyz", AWS_SECRET_ACCESS_KEY="secret-key-xyz",
        PULUMI_CONFIG_PASSPHRASE='passphrase/新+"\nsecond line', PREVIEW_OUTCOME="success",
        PREVIEW_OUTPUT="Previewing update (private-stack):\n+ github:index:Repository demo\n"
                       "Resources:\n    + 2 to create\n    1 unchanged\n")


def pull(env, number=42):
    return dict(number=number, state="open", base={"repo": {"full_name": env["GITHUB_REPOSITORY"]}},
        head={"repo": {"full_name": env["GITHUB_REPOSITORY"]},
              "ref": env["GITHUB_REF"][11:], "sha": env["GITHUB_SHA"]})


def comment(run=122, attempt=1, user=report.BOT, number=7):
    return dict(id=number, user={"login": user, "type": "Bot"},
        body=f"{report.MARKER}\n<!-- repo-ops-run:{run}:{attempt} -->\nprevious result")


class FakeAPI:
    def __init__(self, env):
        self.env = env
        self.prs = [pull(env)]
        self.current = pull(env)
        self.comments = []
        self.calls = []
        self.branch_sha = env["GITHUB_SHA"]

    def __call__(self, method, url, body=None):
        self.calls.append((method, url, body))
        if method != "GET":
            return {"id": 99}
        if "/pulls?" in url:
            return self.prs
        if "/comments?" in url:
            return self.comments
        if "/git/ref/" in url:
            return {"ref": self.env["GITHUB_REF"], "object": {"type": "commit", "sha": self.branch_sha}}
        if "/pulls/42" in url:
            return self.current
        raise AssertionError("Unexpected endpoint")

    def writes(self):
        return [call for call in self.calls if call[0] != "GET"]


class ReportingTests(unittest.TestCase):
    def setUp(self):
        config_fixture.install(self)

    def test_redacts_raw_encoded_overlapping_and_multiline_values(self):
        env = environment()
        env["AWS_SECRET_ACCESS_KEY"] = env["AWS_ACCESS_KEY_ID"] + "-longer"
        values = [env[key] for key in report.SECRET_KEYS]
        variants = []
        for value in values:
            variants.extend((value, quote(value, safe=""),
                json.dumps(value)[1:-1], base64.b64encode(value.encode()).decode(),
                base64.urlsafe_b64encode(value.encode()).decode().rstrip("=")))
        env["PREVIEW_OUTPUT"] = "\n".join(variants) + "\nprivate-bucket/private-prefix/repo-state\n"
        body = report.render(env)
        for value in variants + ["private-bucket", "private-prefix", "repo-state"]:
            self.assertNotIn(value, body)
        self.assertIn("[REDACTED]", body)

    def assert_overlap_publication(self, secrets, output, fragments):
        for outcome in ("success", "failure"):
            with self.subTest(outcome=outcome):
                env = environment()
                env.update(zip(("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
                                "R2_ACCOUNT_ID", "PULUMI_CONFIG_PASSPHRASE"), secrets))
                env.update(PREVIEW_OUTCOME=outcome, PREVIEW_OUTPUT=output)
                api = FakeAPI(env)
                self.assertIn("published", report.publish(env, api))
                self.assertEqual(len(api.writes()), 1)
                body = api.writes()[0][2]["body"]
                self.assertIn(f"preview: {outcome}", body)
                self.assertNotIn(report.WITHHELD, body)
                # Exact diff assertion plus partial-prefix/suffix checks: merely
                # searching for complete secrets misses crossing-overlap leaks.
                self.assertIn("<pre>[REDACTED]</pre>", body)
                for fragment in fragments:
                    self.assertNotIn(fragment, body)
                    self.assertNotIn(fragment, html.unescape(body))

    def test_publish_redacts_crossing_and_chained_original_spans(self):
        blocks = ("sensitive-prefix-", "SHARED-", "sensitive-middle-", "sensitive-tail")
        for count in (3, 4):
            with self.subTest(blocks=count):
                selected = blocks[:count]
                secrets = [a + b for a, b in zip(selected, selected[1:])]
                self.assert_overlap_publication(secrets, "".join(selected), selected)

    def test_publish_redacts_nested_same_start_and_crossing_chain(self):
        # The shorter same-start alternative must not hide the longer one,
        # which in turn must not consume/hide the subsequent crossing matches.
        blocks = ("nested-sensitive-prefix-", "shared-one-", "shared-two-", "sensitive-tail")
        a, b, c, d = blocks
        self.assert_overlap_publication([a, a + b, b + c, c + d], a + b + c + d, blocks)

    def test_publish_redacts_supported_encoded_overlap_spans(self):
        # Three-byte alignment makes base64(A+B) overlap base64(B+C).
        # Other encoders are compositional across these synthetic blocks too.
        blocks = ["prefix<&\"/+", "middle<&\"/+", "bridge<&\"/+", "tail<&\"/+"]
        blocks = [block + "x" * (-len(block.encode()) % 3) for block in blocks]
        encoders = {
            "percent": lambda v: quote(v, safe=""),
            "percent-lower": lambda v: quote(v, safe="").lower(),
            "url-path": lambda v: quote(v, safe="/:"),
            "plus": quote_plus,
            "json": lambda v: json.dumps(v)[1:-1],
            "html": html.escape,
            "html-json": lambda v: html.escape(json.dumps(v)[1:-1]),
            "base64": lambda v: base64.b64encode(v.encode()).decode(),
            "base64-unpadded": lambda v: base64.b64encode(v.encode()).decode().rstrip("="),
            "urlsafe": lambda v: base64.urlsafe_b64encode(v.encode()).decode(),
            "urlsafe-unpadded": lambda v: base64.urlsafe_b64encode(v.encode()).decode().rstrip("="),
        }
        for name, encode in encoders.items():
            for count in (3, 4):
                with self.subTest(encoding=name, blocks=count):
                    selected = blocks[:count]
                    secrets = [a + b for a, b in zip(selected, selected[1:])]
                    self.assert_overlap_publication(secrets, encode("".join(selected)),
                                                    [encode(block) for block in selected])

    def collision_environment(self):
        env = environment()
        env["PULUMI_BACKEND_URL"] = env["PULUMI_BACKEND_URL"].replace(
            "private-bucket/private-prefix/repo-state", "repo-ops/private/repo-ops")
        return env

    def test_public_metadata_collision_publication(self):
        for outcome in ("success", "failure"):
            for update in (False, True):
                for output in ("diff", "empty", "unavailable", "withheld"):
                    with self.subTest(outcome=outcome, update=update, output=output):
                        env = self.collision_environment()
                        env["PREVIEW_OUTCOME"] = outcome
                        values = [env[k] for k in report.SECRET_KEYS]
                        values += ["repo-ops", "private", "/private/repo-ops",
                                   "private/repo-ops", "private-account.r2.cloudflarestorage.com",
                                   "https://private-account.r2.cloudflarestorage.com"]
                        variants = set()
                        for value in values:
                            variants.update((value, value.replace("\r\n", "\n")))
                            for ascii_only in (True, False):
                                variants.add(json.dumps(value, ensure_ascii=ascii_only)[1:-1])
                            for encoded in (quote(value, safe=""), quote(value, safe="/:"), quote_plus(value)):
                                variants.update((encoded, report.re.sub(r"%[0-9A-F]{2}",
                                    lambda m: m[0].lower(), encoded)))
                            for encode in (base64.b64encode, base64.urlsafe_b64encode):
                                encoded = encode(value.encode()).decode()
                                variants.update((encoded, encoded.rstrip("=")))
                        variants.update(html.escape(v) for v in tuple(variants))
                        env["PREVIEW_OUTPUT"] = "\n".join(sorted(variants)) if output == "diff" else ""
                        if output == "unavailable":
                            env["PREVIEW_UNAVAILABLE"] = "Reporter input limit; output unavailable."
                        if output == "withheld":
                            # A credential formed by formatting forces safe fallback.
                            env["AWS_SECRET_ACCESS_KEY"] = "</pre>"
                            env["PREVIEW_OUTPUT"] = "raw-must-not-escape"
                        api = FakeAPI(env)
                        if update:
                            api.comments = [comment()]
                        if output == "withheld":
                            with self.assertRaises(ValueError):
                                report.publish(env, api)
                        else:
                            self.assertIn("published", report.publish(env, api))
                        self.assertEqual(len(api.writes()), 1)
                        self.assertEqual(api.writes()[0][0], "POST")
                        body = api.writes()[0][2]["body"]
                        prefix = report.header(env)
                        self.assertTrue(body.startswith(prefix))
                        self.assertIn(report.MARKER, prefix)
                        self.assertIn("<!-- repo-ops-run:123:1 -->", prefix)
                        self.assertIn("/control-plane/actions/runs/123/attempts/1", prefix)
                        payload = body[len(prefix):]
                        for variant in variants:
                            self.assertNotIn(variant, payload)
                            self.assertNotIn(variant, html.unescape(payload))
                        if output == "withheld":
                            self.assertIn(report.WITHHELD, payload)
                            self.assertNotIn("raw-must-not-escape", body)
                        else:
                            self.assertNotIn(report.WITHHELD, body)

    def test_header_boundary_is_exact_and_not_repeatable(self):
        env = self.collision_environment()
        prefix = report.header(env)
        for body in (prefix + prefix, prefix + html.escape(prefix),
                     "extra" + prefix, prefix.replace("Commit:", "Other:"),
                     prefix + "repo-ops", prefix + "repo&#45;ops"):
            with self.subTest(body=body), self.assertRaises(ValueError):
                report.assert_safe(body, env)
        env["PREVIEW_OUTPUT"] = prefix + "\nrepo-ops\n" + prefix
        api = FakeAPI(env)
        report.publish(env, api)
        payload = api.writes()[0][2]["body"][len(prefix):]
        self.assertNotIn("repo-ops", html.unescape(payload))
        # Notices and footer remain untrusted too, including decoded HTML.
        env["PREVIEW_OUTPUT"] = ""
        env["PREVIEW_UNAVAILABLE"] = "repo-ops"
        api = FakeAPI(env)
        with self.assertRaises(ValueError):
            report.publish(env, api)
        self.assertIn(report.WITHHELD, api.writes()[0][2]["body"])
        env = self.collision_environment()
        env.update(PULUMI_STACK="truncated", PREVIEW_OUTPUT="x" * 60000)
        api = FakeAPI(env)
        with self.assertRaises(ValueError):
            report.publish(env, api)
        self.assertIn(report.WITHHELD, api.writes()[0][2]["body"])

    def test_credentials_in_public_header_never_declassified(self):
        for key in report.CREDENTIAL_KEYS:
            for value in ("repo-ops", "Pulumi"):
                with self.subTest(key=key, value=value):
                    env = self.collision_environment()
                    env[key] = value
                    api = FakeAPI(env)
                    with self.assertRaises(ValueError):
                        report.publish(env, api)
                    self.assertFalse(api.calls)
        # Encoded credential forms in even the trusted header are forbidden.
        env = self.collision_environment()
        for value, public_text in (("a/b", "a%2Fb"), ("a&b", "a&amp;b"),
                                   ("a/b", "YS9i"), ('a"b', 'a\\"b')):
            env["AWS_SECRET_ACCESS_KEY"] = value
            with patch.object(report, "header", return_value=public_text):
                with self.assertRaises(ValueError):
                    report.assert_safe(public_text + "\nsafe", env)

    def test_sanitization_fails_closed_and_marks_job_failed(self):
        env = environment()
        env["PREVIEW_OUTPUT"] = "do-not-publish-raw"
        del env["AWS_SECRET_ACCESS_KEY"]
        api = FakeAPI(env)
        with self.assertRaises(ValueError):
            report.publish(env, api)
        body = api.writes()[0][2]["body"]
        self.assertIn(report.WITHHELD, body)
        self.assertNotIn("do-not-publish-raw", body)

    def test_output_metadata_counts_and_unavailable_failure(self):
        env = environment()
        body = report.render(env)
        self.assertIn("+ 2 to create; 1 unchanged", body)
        self.assertIn("github:index:Repository demo", body)
        self.assertIn(env["GITHUB_SHA"], body)
        self.assertIn("/123/attempts/1", body)
        env.update(PREVIEW_OUTCOME="failure", PREVIEW_OUTPUT="")
        body = report.render(env)
        self.assertIn("preview: failure", body)
        self.assertIn("Resource counts: Unavailable.", body)
        self.assertIn("output is unavailable", body)
        self.assertNotIn("0 to", body)

    def test_html_markdown_controls_and_unicode_length(self):
        env = environment()
        env["PREVIEW_OUTPUT"] = "</pre>```\n@owner <script>bad</script>\n" + ("新&" * 50000)
        body = report.render(env)
        self.assertLess(len(body.encode()), 60000)
        self.assertIn("truncated", body)
        self.assertNotIn("<script>", body)
        self.assertEqual(body.count("</pre>"), 1)
        env["PREVIEW_OUTPUT"] = "owner-\x01token-xyz"
        self.assertNotIn("owner-token-xyz", report.render(env))

    def test_json_stdin_transport_large_and_adversarial(self):
        # Run the exact workflow shell shape, replacing only the reporter with a
        # JSON echo consumer. json.dumps models toJSON's scalar JSON contract.
        import validate
        workflow = validate.load(Path(__file__).resolve().parents[1] / ".github/workflows/apply.yml")
        template = workflow["jobs"]["apply"]["steps"][4]["run"]
        template = template.replace(".venv/bin/python scripts/preview_comment.py", "python3 -c 'import sys,json; sys.stdout.write(json.load(sys.stdin))'")
        for value in ("", "x" * 300000, '\nREPO_OPS_PREVIEW_JSON\n$(exit 19) `exit 20` ${HOME} \\\n\"\'\r\n新\u2028end'):
            script = template.replace("${{ toJSON(steps.pulumi.outputs.output || '') }}", json.dumps(value, ensure_ascii=False))
            # Feed the generated script over stdin, never argv/env either.
            result = subprocess.run(["bash", "-e"], input=script.encode(), capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.decode(), value)
            self.assertEqual(report.read_output(io.StringIO(json.dumps(value))), (value, ""))

    def test_bounded_input_and_invalid_json(self):
        output, notice = report.read_output(io.StringIO('"' + "x" * report.MAX_INPUT + '"'))
        self.assertEqual(output, "")
        env = environment()
        env.update(PREVIEW_OUTPUT=output, PREVIEW_UNAVAILABLE=notice)
        body = report.render(env)
        self.assertIn("input limit", body)
        self.assertIn("Resource counts: Unavailable.", body)
        for data in ('{"not": "a string"}', '"unterminated', 'null'):
            with self.assertRaises(ValueError):
                report.read_output(io.StringIO(data))

    def test_final_body_checks_formatting_overlap_and_truncation(self):
        for secret, text in (("amp", "&"), ("</pre>", "ordinary diff"),
                             ("[REDACTED]tail", "owner-token-xyztail")):
            env = environment()
            env.update(AWS_SECRET_ACCESS_KEY=secret, PREVIEW_OUTPUT=text)
            body = report.render(env)
            self.assertNotIn(secret, body)
            self.assertNotIn(secret, html.unescape(body))
            self.assertTrue(report.WITHHELD in body or "[REDACTED]" in body)
        env = environment()
        env["PREVIEW_OUTPUT"] = "x" * 55990 + env["REDACT_REPO_OPS_PAT"] + "x" * 100
        body = report.render(env)
        self.assertNotIn(env["REDACT_REPO_OPS_PAT"], body)
        self.assertLess(len(body.encode()), 60000)
        # If even a fixed notice or header matches a known secret, no API call.
        env["AWS_SECRET_ACCESS_KEY"] = "Pulumi"
        api = FakeAPI(env)
        with self.assertRaises(ValueError):
            report.publish(env, api)
        self.assertFalse(api.calls)

    def test_escaped_secret_forms_and_crlf(self):
        env = environment()
        secret = env["PULUMI_CONFIG_PASSPHRASE"]
        env["PREVIEW_OUTPUT"] = html.escape(secret) + "\n" + html.escape(json.dumps(secret)[1:-1])
        self.assertNotIn(html.escape(secret), report.render(env))
        env["PULUMI_CONFIG_PASSPHRASE"] = "first\r\nsecond"
        env["PREVIEW_OUTPUT"] = "first\nsecond"
        self.assertNotIn("first\nsecond", report.render(env))

    def test_create_exact_branch_lookup_and_builtin_token(self):
        for ref in (environment()["GITHUB_REF"], "refs/heads/repo-ops-r2-agent"):
            with self.subTest(ref=ref):
                env = dict(environment(), GITHUB_REF=ref)
                api = FakeAPI(env)
                self.assertIn("published", report.publish(env, api))
                expected = urlencode({"state": "open", "head": "fork-owner:" + env["GITHUB_REF"][11:]})
                self.assertIn(expected, api.calls[0][1])
                self.assertEqual(api.writes()[0][0:2], ("POST", config_fixture.API + "/issues/42/comments"))

    def test_no_pr_foreign_closed_wrong_branch_or_stale_sha(self):
        env = environment()
        bad_prs = [None, pull(env), pull(env), pull(env), pull(env)]
        bad_prs[1]["head"]["repo"]["full_name"] = "attacker/repo-ops"
        bad_prs[2]["state"] = "closed"
        bad_prs[3]["head"]["ref"] = "other"
        bad_prs[4]["head"]["sha"] = "b" * 40
        for pr in bad_prs:
            api = FakeAPI(env)
            api.prs = [] if pr is None else [pr]
            self.assertIn("No matching", report.publish(env, api))
            self.assertFalse(api.writes())

    def test_changed_head_or_closed_pr_before_submission(self):
        env = environment()
        for change in ("branch", "pr", "closed"):
            api = FakeAPI(env)
            if change == "branch":
                api.branch_sha = "b" * 40
                with self.assertRaises(ValueError):
                    report.publish(env, api)
            else:
                if change == "pr":
                    api.current["head"]["sha"] = "b" * 40
                else:
                    api.current["state"] = "closed"
                self.assertIn("changed or closed", report.publish(env, api))
            self.assertFalse(api.writes())

    def test_appends_comment_and_rejects_stale_rerun(self):
        env = environment()
        for old in (comment(122), comment(123, 1)):
            api = FakeAPI(env)
            api.comments = [comment(user="other-bot"), old]
            report.publish(env, api)
            self.assertEqual(api.writes()[0][0:2], ("POST", config_fixture.API + "/issues/42/comments"))
        for newer in (comment(124), comment(123, 2)):
            api = FakeAPI(env)
            api.comments = [newer]
            self.assertIn("newer", report.publish(env, api))
            self.assertFalse(api.writes())
        api = FakeAPI(env)
        api.comments = [comment(user="other-bot")]
        report.publish(env, api)
        self.assertEqual(api.writes()[0][0], "POST")

    def test_pagination_and_ambiguous_pr_fail_closed(self):
        calls = []
        def api(method, url):
            calls.append(url)
            return [{}] * 100 if url.endswith("&page=1") else [{"id": 2}]
        self.assertEqual(len(list(report.pages(api, config_fixture.API + "/issues/42/comments"))), 101)
        self.assertIn("page=2", calls[-1])
        env = environment()
        api = FakeAPI(env)
        api.prs.append(pull(env, 43))
        with self.assertRaises(ValueError):
            report.publish(env, api)
        self.assertFalse(api.writes())

    def test_main_wrong_event_and_skipped_action_rejected(self):
        env = environment()
        for key, value in (("GITHUB_REF", "refs/heads/main"), ("PREVIEW_OUTCOME", "skipped"),
                           ("GITHUB_EVENT_NAME", "pull_request_target"), ("EVENT_DELETED", "true")):
            candidate = dict(env, **{key: value})
            api = FakeAPI(candidate)
            with self.assertRaises(ValueError):
                report.publish(candidate, api)
            self.assertFalse(api.calls)

    def test_api_failure_logs_no_sensitive_details(self):
        env = environment()
        output = io.StringIO()
        with patch.dict(report.os.environ, env, clear=True), patch.object(report.sys, "stdin", io.StringIO('""')), patch.object(report, "GitHub") as api:
            api.return_value.side_effect = RuntimeError("sensitive API response and token")
            with contextlib.redirect_stderr(output):
                self.assertEqual(report.main(), 1)
        self.assertNotIn("sensitive API response", output.getvalue())

    def test_stage_diagnostics_are_fixed_and_safe(self):
        for label in ("input", "identity", "redaction", "pr-lookup", "comments", "head", "publication"):
            env = self.collision_environment()
            stderr = io.StringIO()
            real_api = FakeAPI(env)
            def api(method, url, body=None):
                fail = ((label == "pr-lookup" and "/pulls?" in url) or
                        (label == "comments" and "/comments?" in url) or
                        (label == "head" and "/git/ref/" in url) or
                        (label == "publication" and method != "GET"))
                if fail:
                    raise RuntimeError("sensitive API body https://private.invalid secret-name")
                return real_api(method, url, body)
            if label == "identity":
                env["GITHUB_EVENT_NAME"] = "pull_request_target"
            if label == "redaction":
                env["AWS_SECRET_ACCESS_KEY"] = "repo-ops"
            stdin = "not-json" if label == "input" else '""'
            with patch.dict(report.os.environ, env, clear=True), \
                    patch.object(report.sys, "stdin", io.StringIO(stdin)), \
                    patch.object(report, "GitHub", return_value=api), \
                    contextlib.redirect_stderr(stderr):
                self.assertEqual(report.main(), 1)
            lines = stderr.getvalue().splitlines()
            self.assertIn(f"Preview comment stage failed: {label}.", lines)
            self.assertTrue(all(line in (
                f"Preview comment stage failed: {label}.",
                "Preview comment failed. No raw output or API error details were logged.") for line in lines))

    def test_transport_uses_only_workflow_token_and_rejects_redirect(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{}'
        with patch.object(report.urllib.request, "build_opener") as builder:
            builder.return_value.open.return_value = response
            report.GitHub("workflow-token")("POST", config_fixture.API + "/issues/42/comments", {"body": "safe"})
            request = builder.return_value.open.call_args.args[0]
            self.assertEqual(request.get_header("Authorization"), "Bearer workflow-token")
            self.assertEqual(json.loads(request.data), {"body": "safe"})
        with self.assertRaises(ValueError):
            report.GitHub("workflow-token")("GET", "https://attacker.invalid")
        with self.assertRaises(ValueError):
            report.NoRedirect().redirect_request(None, None, 301, "Moved", {}, "https://attacker.invalid")


if __name__ == "__main__":
    unittest.main()
