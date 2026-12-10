import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import preflight
import validate


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.env = dict(GITHUB_REPOSITORY="mickmister/repo-ops", GITHUB_REPOSITORY_OWNER="mickmister",
                        GITHUB_REF="refs/heads/main", REPO_OPS_ENABLED="true", GITHUB_EVENT_NAME="push",
                        GITHUB_API_URL="https://api.github.com", GITHUB_SHA="a" * 40,
                        PULUMI_BACKEND_URL="s3://example/state/repo-ops", PULUMI_STACK="prod",
                        AWS_REGION="us-east-1", AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test",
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
            lambda d: d["jobs"]["apply"]["steps"][0]["with"].update({"persist-credentials": "true"}),
            lambda d: d["jobs"]["apply"]["steps"][1].update(run="echo bypass"),
            lambda d: d["jobs"]["apply"]["steps"][2]["with"].update(upsert="true"),
            lambda d: d["jobs"]["apply"]["steps"][2].update(uses="pulumi/actions@main"),
        ]
        for mutation in mutations:
            doc = copy.deepcopy(original)
            mutation(doc)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate.workflow(doc)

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
