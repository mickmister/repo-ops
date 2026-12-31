import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import preflight
import validate
import config_fixture


class GuardTests(unittest.TestCase):
    def setUp(self):
        config_fixture.install(self)
        self.env = dict(GITHUB_REPOSITORY="fork-owner/control-plane", GITHUB_REPOSITORY_OWNER="fork-owner",
                        GITHUB_REF="refs/heads/main", PULUMI_COMMAND="up", EVENT_DELETED="false", GITHUB_EVENT_NAME="push",
                        GITHUB_API_URL="https://api.github.com", GITHUB_SHA="a" * 40,
                        PULUMI_BACKEND_URL=("s3://repo-ops-state/private/repo-ops?region=auto&"
                                            "endpoint=https%3A%2F%2F" + "a" * 32 +
                                            ".r2.cloudflarestorage.com&s3ForcePathStyle=true"),
                        R2_ACCOUNT_ID="a" * 32, PULUMI_STACK="prod",
                        AWS_REGION="auto", AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test",
                        PULUMI_CONFIG_PASSPHRASE="test", GITHUB_TOKEN="test", GH_READ_TOKEN="test")

    def head(self, env):
        return {"ref": env["GITHUB_REF"], "object": {"type": "commit", "sha": env["GITHUB_SHA"]}}

    def test_current_and_manual(self):
        for event in ("push", "workflow_dispatch"):
            for branch in ("main", "repo-ops-r2-agent", "repo-ops-r2-agent/child", "main/child", "Main", "feature/nested", "café/新#100%", "topic;$x"):
                env = dict(self.env, GITHUB_EVENT_NAME=event, GITHUB_REF="refs/heads/" + branch,
                           EVENT_DELETED="false" if event == "push" else "null",
                           PULUMI_COMMAND="up" if branch == "main" else "preview")
                with self.subTest(event=event, branch=branch):
                    preflight.check_head(env, lambda url: self.head(env))

    def test_exact_branch_encoding(self):
        env = dict(self.env, GITHUB_REF="refs/heads/topic/新#100%", PULUMI_COMMAND="preview")
        urls = []
        preflight.check_head(env, lambda url: urls.append(url) or self.head(env))
        self.assertEqual(urls, ["https://api.github.com/repos/fork-owner/control-plane/git/ref/heads/topic/%E6%96%B0%23100%25"])

    def test_ref_command_and_deletion_rejections(self):
        for ref in ("refs/tags/main", "refs/pull/1/head", "refs/heads/", "refs/heads/a..b",
                    "refs/heads/a.lock", "refs/heads/a b", "refs/heads/a//b", "refs/heads/a@{b"):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                preflight.check_inputs(dict(self.env, GITHUB_REF=ref))
        for ref, command in (("main", "preview"), ("feature", "up"), ("main/child", "up"),
                              ("repo-ops-r2-agent", "up"), ("repo-ops-r2-agent/child", "up"),
                             ("Main", "up"), ("feature", "destroy"), ("feature", "preview --refresh")):
            with self.subTest(ref=ref, command=command), self.assertRaises(ValueError):
                preflight.check_inputs(dict(self.env, GITHUB_REF="refs/heads/" + ref, PULUMI_COMMAND=command))
        for deleted in ("true", "null", "", "False"):
            with self.subTest(deleted=deleted), self.assertRaises(ValueError):
                preflight.check_inputs(dict(self.env, EVENT_DELETED=deleted))

    def test_missing_every_input(self):
        for key in self.env:
            with self.subTest(key=key), self.assertRaises(ValueError):
                preflight.check_inputs({k: v for k, v in self.env.items() if k != key})

    def test_rejected_inputs(self):
        cases = {"GITHUB_REPOSITORY": "attacker/repo-ops", "GITHUB_REPOSITORY_OWNER": "attacker",
                 "GITHUB_REF": "refs/tags/main", "PULUMI_COMMAND": "destroy",
                 "GITHUB_EVENT_NAME": "pull_request_target", "GITHUB_API_URL": "https://attacker.invalid",
                 "GITHUB_SHA": "not-a-sha", "PULUMI_STACK": "org/project/stack"}
        for key, value in cases.items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                preflight.check_inputs(dict(self.env, **{key: value}))
        for url in ("https://api.pulumi.com", "file:///tmp/state", "s3://bucket", "s3://u:p@bucket/prefix",
                    "s3://bucket/prefix?endpoint=attacker", "s3://bucket/a/../b", " s3://bucket/prefix"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                preflight.check_inputs(dict(self.env, PULUMI_BACKEND_URL=url))

    def test_r2_canonical_urls(self):
        url = self.env["PULUMI_BACKEND_URL"]
        for candidate in (url, url.replace("https%3A%2F%2F", "https://"),
                          url.replace("private/repo-ops", "state_1/production-2")):
            with self.subTest(url=candidate):
                preflight.check_inputs(dict(self.env, PULUMI_BACKEND_URL=candidate))

    def test_r2_url_rejections(self):
        url = self.env["PULUMI_BACKEND_URL"]
        cases = [
            url.replace("a" * 32, "b" * 32),
            url.replace("r2.cloudflarestorage.com", "attacker.invalid"),
            url.replace("r2.cloudflarestorage.com", "r2.cloudflarestorage.com.attacker.invalid"),
            url.replace("https%3A", "http%3A"),
            url.replace(".r2.", ".eu.r2."),
            url.replace("region=auto", "region=us-east-1"),
            url.replace("region=auto&", ""),
            url.replace("s3ForcePathStyle=true", "s3ForcePathStyle=false"),
            url.replace("&s3ForcePathStyle=true", ""),
            url.replace("endpoint=", "destination="),
            url.replace("repo-ops-state", "UPPERCASE"),
            url.replace("repo-ops-state", "ab"),
            url.replace("repo-ops-state", "bucket.example"),
            url.replace("repo-ops-state", "u:p@bucket"),
            url.replace("repo-ops-state", "bucket:443"),
        ]
        cases.extend(url.replace("private/repo-ops", p) for p in (
            "../state", "a/../b", "a/./b", "a//b", "a/", "%2e%2e/state",
            "a%2Fb", "a%252Fb", "a\\\\b", "a\n/b"))
        cases.extend(url + suffix for suffix in (
            "&region=auto", "&region=us-east-1", "&awssdk=v2", "&awssdk=v1",
            "&disableSSL=true", "&disableSSL=false", "&profile=other", "&unknown=x", "#fragment", "&"))
        cases.extend((url.replace("https%3A%2F%2F", "https%253A%252F%252F"),
                      url.replace("region=", "%72egion="),
                      url.replace(".com&", ".com%2F&")))
        for candidate in cases:
            with self.subTest(url=candidate), self.assertRaises(ValueError):
                preflight.check_inputs(dict(self.env, PULUMI_BACKEND_URL=candidate))
        for key, value in (("R2_ACCOUNT_ID", "bad"), ("R2_ACCOUNT_ID", "A" * 32),
                           ("AWS_REGION", "us-east-1")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                preflight.check_inputs(dict(self.env, **{key: value}))

    def test_stale_or_failed_read(self):
        from urllib.error import HTTPError
        for branch in ("main", "repo-ops-r2-agent", "feature/nested"):
            env = dict(self.env, GITHUB_REF="refs/heads/" + branch,
                       PULUMI_COMMAND="up" if branch == "main" else "preview")
            for response in ({}, [], {"ref": env["GITHUB_REF"]},
                             dict(self.head(env), ref="refs/heads/other"),
                             {"ref": env["GITHUB_REF"], "object": {"type": "commit", "sha": "b" * 40}},
                             {"ref": env["GITHUB_REF"], "object": {"type": "tag", "sha": "a" * 40}}):
                with self.subTest(branch=branch, response=response), self.assertRaises(ValueError):
                    preflight.check_head(env, lambda url: response)
            for code in (404, 410, 500):
                def failed(url):
                    raise HTTPError(url, code, "private detail", {}, None)
                with self.subTest(code=code), self.assertRaises(HTTPError):
                    preflight.check_head(env, failed)

    def test_http_transport_exact_ref_and_deleted_response(self):
        from unittest.mock import patch, MagicMock
        from urllib.error import HTTPError
        import contextlib
        import io
        env = dict(self.env, GITHUB_REF="refs/heads/topic/新#100%", PULUMI_COMMAND="preview")
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps(self.head(env)).encode()
        with patch.dict(preflight.os.environ, env, clear=True), contextlib.redirect_stdout(io.StringIO()):
            with patch.object(preflight.urllib.request, "urlopen", return_value=response) as fetch:
                self.assertEqual(preflight.main(), 0)
                request = fetch.call_args.args[0]
                self.assertEqual(request.full_url, preflight.branch_url(env))
                self.assertEqual(request.get_header("Authorization"), "Bearer test")
            with patch.object(preflight.urllib.request, "urlopen", side_effect=HTTPError(
                    "https://private.invalid", 404, "deleted branch private detail", {}, None)):
                output = io.StringIO()
                with contextlib.redirect_stderr(output):
                    self.assertEqual(preflight.main(), 1)
                self.assertNotIn("private", output.getvalue())

    def test_generic_failure_logs(self):
        from unittest.mock import patch
        import contextlib
        import io
        for error in (ValueError("secret URL/stack"), RuntimeError("private API error")):
            output = io.StringIO()
            with patch.object(preflight, "check_head", side_effect=error), contextlib.redirect_stderr(output):
                self.assertEqual(preflight.main(), 1)
            self.assertNotIn(str(error), output.getvalue())


class StaticTests(unittest.TestCase):
    def test_real_documents(self):
        validate.main()

    def test_privileged_workflow_mutations(self):
        original = validate.load(ROOT / ".github/workflows/apply.yml")
        mutations = [
            lambda d: d["on"].update(pull_request_target={}),
            lambda d: d["on"]["push"].update(tags=["*"]),
            lambda d: d["permissions"].update(contents="write"),
            lambda d: d["concurrency"].update({"cancel-in-progress": "true"}),
            lambda d: d["jobs"]["apply"].update(environment="ungated"),
            lambda d: d["jobs"]["apply"].update({"if": "true"}),
            lambda d: d["jobs"]["apply"]["steps"][0]["with"].update({"persist-credentials": "true"}),
            lambda d: d["jobs"]["apply"]["steps"][0]["with"].update(ref="${{ github.ref }}"),
            lambda d: d["jobs"]["apply"]["steps"][2].update(run="echo bypass"),
            lambda d: d["jobs"]["apply"]["steps"][3]["with"].update(upsert="true"),
            lambda d: d["jobs"]["apply"]["steps"][3].update(uses="pulumi/actions@main"),
            lambda d: d["jobs"]["apply"]["steps"][2]["env"].update(R2_ACCOUNT_ID="other"),
            lambda d: d["jobs"]["apply"]["steps"][3]["env"].update(AWS_REGION="us-east-1"),
            lambda d: d["jobs"]["apply"]["steps"][3]["env"].update(PULUMI_BACKEND_URL="s3://other/state"),
            lambda d: d["jobs"]["apply"]["steps"][3]["env"].update(AWS_ACCESS_KEY_ID="wrong"),
            lambda d: d["on"]["push"].update(branches=["*"]),
            lambda d: d["on"].update(workflow_dispatch={"inputs": {"mode": {"default": "up"}}}),
            lambda d: d["jobs"]["apply"]["steps"][2]["env"].update(EVENT_DELETED="false"),
            lambda d: d["jobs"]["apply"]["steps"][4].update({"if": "always()"}),
            lambda d: d["jobs"]["apply"]["steps"][4].update({"continue-on-error": "true"}),
            lambda d: d["jobs"]["apply"]["steps"][4]["env"].update(GH_COMMENT_TOKEN="${{ secrets.REPO_OPS_PAT }}"),
            lambda d: d["jobs"]["apply"]["steps"][4]["env"].pop("PULUMI_STACK"),
            lambda d: d["jobs"]["apply"]["steps"][4].update(run="echo $PREVIEW_OUTPUT"),
            lambda d: d["jobs"]["apply"]["steps"][4]["env"].update(PREVIEW_OUTPUT="${{ steps.pulumi.outputs.output }}"),
            lambda d: d["jobs"]["apply"]["steps"][4].update(run="python3 scripts/preview_comment.py <<EOF\n${{ steps.pulumi.outputs.output }}\nEOF\n"),
            lambda d: d["jobs"]["apply"]["steps"][3]["with"].update({"suppress-outputs": "false"}),
            lambda d: d["permissions"].update({"issues": "write"}),
        ]
        for mutation in mutations:
            doc = copy.deepcopy(original)
            mutation(doc)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate.workflow(doc)

    def test_routing_and_success_bypasses_rejected(self):
        original = validate.load(ROOT / ".github/workflows/apply.yml")
        def rejected(doc):
            with self.assertRaises(ValueError):
                validate.workflow(doc)
        for index in (2, 3):
            for field, value in (("if", "always()"), ("if", "failure()"), ("if", "true"),
                                 ("continue-on-error", "true")):
                doc = copy.deepcopy(original)
                doc["jobs"]["apply"]["steps"][index][field] = value
                with self.subTest(index=index, field=field, value=value):
                    rejected(doc)
        for index, field in ((2, "env"), (3, "env"), (3, "with"), (4, "env")):
            source = original["jobs"]["apply"]["steps"][index][field]
            for key, value in source.items():
                if "secrets." not in value and key not in ("GH_READ_TOKEN", "GH_COMMENT_TOKEN"):
                    continue
                doc = copy.deepcopy(original)
                doc["jobs"]["apply"]["steps"][index][field][key] = value.replace("secrets.", "vars.").replace("github.token", "secrets.REPO_OPS_PAT")
                with self.subTest(index=index, field=field, key=key):
                    rejected(doc)
        for fragment in ("startsWith(github.ref, 'refs/heads/') && ",
                         "github.event.deleted == false", "github.event_name == 'push'"):
            doc = copy.deepcopy(original)
            guard = " ".join(doc["jobs"]["apply"]["if"].split())
            doc["jobs"]["apply"]["if"] = guard.replace(fragment, "true" if not fragment.endswith(" ") else "")
            with self.subTest(removed_guard=fragment):
                rejected(doc)
        for command in ("up", "preview", "${{ inputs.mode }}",
                        "${{ github.ref_name == 'main' && 'up' || 'preview' }}"):
            for index, field, key in ((2, "env", "PULUMI_COMMAND"), (3, "with", "command")):
                doc = copy.deepcopy(original)
                doc["jobs"]["apply"]["steps"][index][field][key] = command
                with self.subTest(command=command, index=index):
                    rejected(doc)
        for mutation in (
            lambda steps: steps.pop(1),
            lambda steps: steps.reverse(),
            lambda steps: steps.append({"run": "echo bypass"}),
        ):
            doc = copy.deepcopy(original)
            mutation(doc["jobs"]["apply"]["steps"])
            rejected(doc)

    def test_schema_rejects_typos_roles_and_unprotected_resources(self):
        original = validate.load(ROOT / "examples/disposable/Pulumi.yaml")
        schema = json.loads((ROOT / ".cache/github-schema.json").read_text())
        mutations = [
            lambda d: d["resources"]["sandbox"]["properties"].update(visiblity="public"),
            lambda d: d["resources"]["agent"]["properties"].update(permission="admin"),
            lambda d: d["resources"]["sandbox"]["options"].update(protect="false"),
            lambda d: d["resources"]["sandbox"]["options"].update(importID="oops"),
            lambda d: d["resources"]["main"]["properties"]["requiredPullRequestReviews"][0].update(dismissStaleReview="true"),
        ]
        for mutation in mutations:
            doc = copy.deepcopy(original)
            mutation(doc)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate.project(doc, schema)

    def test_personal_account_rejects_org_only_dismissal_controls(self):
        original = validate.load(ROOT / "examples/disposable/Pulumi.yaml")
        schema = json.loads((ROOT / ".cache/github-schema.json").read_text())
        validate.project(original, schema)
        # Even false/empty inputs must be omitted for personal repositories.
        for key, value in (("restrictDismissals", "true"), ("restrictDismissals", "false"),
                           ("dismissalRestrictions", ["/fork-owner"]), ("dismissalRestrictions", [])):
            doc = copy.deepcopy(original)
            doc["resources"]["main"]["properties"]["requiredPullRequestReviews"][0][key] = value
            with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, "organization-only"):
                validate.project(doc, schema)

    def test_native_yaml_adoption_needs_no_validator_edit(self):
        doc = validate.load(ROOT / "Pulumi.yaml")
        schema = json.loads((ROOT / ".cache/github-schema.json").read_text())
        doc["resources"]["deliberatelyAdopted"] = {
            "type": "github:index/repository:Repository",
            "options": {"provider": "${github}", "protect": "true", "import": "approved-existing-repo"},
            "properties": {"name": "approved-existing-repo", "visibility": "public"},
        }
        validate.project(doc, schema)
        # Exercise main too, so an exact-root-resource assertion cannot regress.
        from unittest.mock import patch
        real_load = validate.load
        with patch.object(validate, "load", side_effect=lambda path: doc if Path(path) == ROOT / "Pulumi.yaml" else real_load(path)):
            validate.main()
        del doc["resources"]["deliberatelyAdopted"]["options"]["protect"]
        with self.assertRaisesRegex(ValueError, "Protect and explicit provider"):
            validate.project(doc, schema)

    def test_pr_validation_has_no_privileged_channel(self):
        doc = validate.load(ROOT / ".github/workflows/validate.yml")
        self.assertEqual(set(doc["on"]), {"pull_request", "push"})
        self.assertEqual(doc["permissions"], {"contents": "read"})
        text = (ROOT / ".github/workflows/validate.yml").read_text()
        for forbidden in ("secrets.", "environment:", "pull_request_target", "upload-artifact", "pulumi/actions"):
            self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
