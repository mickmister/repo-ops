import copy
import json
from pathlib import Path
import sys
import unittest
import os
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import preflight
import validate


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.env = dict(GITHUB_REPOSITORY="mickmister/repo-ops", GITHUB_REPOSITORY_OWNER="mickmister",
                        GITHUB_REF="refs/heads/main", REPO_OPS_ENABLED="true", GITHUB_EVENT_NAME="push",
                        GITHUB_API_URL="https://api.github.com", GITHUB_SHA="a" * 40,
                        PULUMI_BACKEND_URL=("s3://repo-ops-state/private/repo-ops?region=auto&"
                                            "endpoint=https%3A%2F%2F" + "a" * 32 +
                                            ".r2.cloudflarestorage.com&s3ForcePathStyle=true"),
                        R2_ACCOUNT_ID="a" * 32, PULUMI_STACK="prod",
                        AWS_REGION="auto", AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test",
                        PULUMI_CONFIG_PASSPHRASE="test", GITHUB_TOKEN="test", GH_READ_TOKEN="test")

    def test_current_and_manual(self):
        for event in ("push", "workflow_dispatch"):
            self.env["GITHUB_EVENT_NAME"] = event
            preflight.check_main(self.env, lambda: {"sha": "a" * 40})

    def test_missing_every_input(self):
        for key in self.env:
            with self.subTest(key=key), self.assertRaises(ValueError):
                preflight.check_inputs({k: v for k, v in self.env.items() if k != key})

    def test_rejected_inputs(self):
        cases = {"GITHUB_REPOSITORY": "attacker/repo-ops", "GITHUB_REPOSITORY_OWNER": "attacker",
                 "GITHUB_REF": "refs/tags/main", "REPO_OPS_ENABLED": "false",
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
        with self.assertRaises(ValueError):
            preflight.check_main(self.env, lambda: {"sha": "b" * 40})
        with self.assertRaises(ValueError):
            preflight.check_main(self.env, lambda: {})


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
            lambda d: d["jobs"]["apply"]["steps"][1]["with"].update({"persist-credentials": "true"}),
            lambda d: d["jobs"]["apply"]["steps"][2].update(run="echo bypass"),
            lambda d: d["jobs"]["apply"]["steps"][3]["with"].update(upsert="true"),
            lambda d: d["jobs"]["apply"]["steps"][3].update(uses="pulumi/actions@main"),
            lambda d: d["jobs"]["apply"]["steps"][2]["env"].update(R2_ACCOUNT_ID="other"),
            lambda d: d["jobs"]["apply"]["steps"][3]["env"].update(AWS_REGION="us-east-1"),
            lambda d: d["jobs"]["apply"]["steps"][3]["env"].update(PULUMI_BACKEND_URL="s3://other/state"),
            lambda d: d["jobs"]["apply"]["steps"][3]["env"].update(AWS_ACCESS_KEY_ID="wrong"),
        ]
        for mutation in mutations:
            doc = copy.deepcopy(original)
            mutation(doc)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate.workflow(doc)

    def test_secret_gate_execution(self):
        gate = validate.load(ROOT / ".github/workflows/apply.yml")["jobs"]["apply"]["steps"][0]
        for value in (None, "", "false", "true", "TRUE", "True", "1", " true", "true\n",
                      "true\nenabled=true", '$(printf leaked)', '*'):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / "output"
                env = {"PATH": os.defpath, "GITHUB_OUTPUT": str(output)}
                if value is not None:
                    env["REPO_OPS_ENABLED"] = value
                result = subprocess.run(["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", gate["run"]],
                                        env=env, capture_output=True, text=True, check=True)
                self.assertEqual(result.stdout, "")
                self.assertEqual(result.stderr, "")
                self.assertEqual(output.read_text(), "enabled=true\n" if value == "true" else "enabled=false\n")

    def test_secret_gate_bypasses_rejected(self):
        original = validate.load(ROOT / ".github/workflows/apply.yml")
        def rejected(doc):
            with self.assertRaises(ValueError):
                validate.workflow(doc)
        for index in (2, 3):
            for condition in (None, "true", "always()", "steps.enable.outputs.enabled",
                              "steps.enable.outputs.enabled != 'false'",
                              "always() && steps.enable.outputs.enabled == 'true'"):
                doc = copy.deepcopy(original)
                step = doc["jobs"]["apply"]["steps"][index]
                if condition is None:
                    del step["if"]
                else:
                    step["if"] = condition
                with self.subTest(index=index, condition=condition):
                    rejected(doc)
        for key, value in (("id", "other"), ("if", "false"), ("run", "echo enabled=true >> \"$GITHUB_OUTPUT\""),
                           ("env", {"REPO_OPS_ENABLED": "${{ vars.REPO_OPS_ENABLED }}"})):
            doc = copy.deepcopy(original)
            doc["jobs"]["apply"]["steps"][0][key] = value
            with self.subTest(gate_field=key):
                rejected(doc)
        for index, field in ((2, "env"), (3, "env"), (3, "with")):
            source = original["jobs"]["apply"]["steps"][index][field]
            for key, value in source.items():
                if "secrets." not in value and key != "GH_READ_TOKEN":
                    continue
                doc = copy.deepcopy(original)
                doc["jobs"]["apply"]["steps"][index][field][key] = value.replace("secrets.", "vars.").replace("github.token", "secrets.REPO_OPS_PAT")
                with self.subTest(index=index, field=field, key=key):
                    rejected(doc)
        for mutation in (
            lambda steps: steps.pop(0),
            lambda steps: steps.reverse(),
            lambda steps: steps[2].update({"continue-on-error": "true"}),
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
                           ("dismissalRestrictions", ["/mickmister"]), ("dismissalRestrictions", [])):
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
