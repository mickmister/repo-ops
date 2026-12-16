"""YAML-only portability, mechanical routing, and fail-closed metadata."""
import copy
import io
import contextlib
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import deployment
import preflight
import preview_comment
import accept_invitations
import config_fixture
from test_preview_comment import environment, FakeAPI


class PortabilityTests(unittest.TestCase):
    def test_fixture_and_validation_do_not_inherit_root_routing(self):
        import validate
        real_load = deployment.load

        def alternate_root(path):
            doc = real_load(path)
            if Path(path) == deployment.ROOT / "Pulumi.yaml":
                doc["variables"].update(applyBranch="release/stable",
                                        approvalEnvironment="reviewed-deploy")
            return doc

        with patch.object(deployment, "load", side_effect=alternate_root), \
                patch.object(validate, "load", side_effect=alternate_root):
            fixture = deployment.parse(config_fixture.document())
            self.assertEqual(fixture.apply_branch, "main")
            self.assertEqual(fixture.environment, "test-approval")
            self.assertEqual(deployment.current().apply_ref, "refs/heads/release/stable")
            validate.main()

    def test_codeowners_rendering_and_drift_detection(self):
        import tempfile
        config = deployment.parse(config_fixture.document())
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".github").mkdir()
            with patch.object(deployment, "ROOT", root), \
                    patch.object(deployment, "current", return_value=config):
                deployment.main(["--render-codeowners"])
                contents = (root / ".github/CODEOWNERS").read_text()
                self.assertIn(f"* @{config.owner}\n", contents)
                deployment.check_codeowners(config)
                (root / ".github/CODEOWNERS").write_text("# owner declaration removed\n")
                with self.assertRaisesRegex(ValueError, "CODEOWNERS differs"):
                    deployment.check_codeowners(config)
                with self.assertRaises(ValueError):
                    deployment.main(["--render-codeowners", "arbitrary/path"])

    def test_alternate_deployment_add_remove_and_no_grants(self):
        doc = config_fixture.document()
        doc["variables"].update(deploymentOwner="another-owner", controlRepository="automation",
                                applyBranch="release/stable", approvalEnvironment="reviewed-deploy",
                                agentLogin="another-robot", agentId="987654")
        doc["resources"]["newRepo"] = {
            "type": deployment.REPOSITORY, "properties": {"name": "new-project", "allowAutoMerge": "${unresolvedNativeExpression}"},
            "options": {"provider": "${github}", "protect": "true"}}
        doc["resources"]["newGrant"] = {
            "type": deployment.COLLABORATOR,
            "properties": {"repository": "${newRepo.name}", "username": "${agentLogin}", "permission": "push"},
            "options": {"provider": "${github}", "protect": "true"}}
        doc["resources"]["accessOnlyGrant"] = {
            "type": deployment.COLLABORATOR,
            "properties": {"repository": "existing-project", "username": "${agentLogin}", "permission": "push"},
            "options": {"provider": "${github}", "protect": "true"}}
        config = deployment.parse(doc)
        self.assertNotIn("existing-project", config.repositories.values())
        self.assertIn(config.owner + "/existing-project", config.grants)
        env = environment()
        env.update(GITHUB_REPOSITORY=config.full_repository, GITHUB_REPOSITORY_OWNER=config.owner,
                   GITHUB_REF=config.apply_ref, GH_READ_TOKEN="read", PULUMI_COMMAND="up")
        with patch.object(deployment, "current", return_value=config):
            preflight.check_identity(env)
            self.assertEqual(preflight.branch_url(env), config.api + "/git/ref/heads/release/stable")
            self.assertIn(config.full_repository + "/actions/runs/", preview_comment.header(env))
            env["GITHUB_REF"] = "refs/heads/feature/new"
            api = FakeAPI(env)
            preview_comment.publish(env, api)
            self.assertTrue(all(url.startswith(config.api + "/") for method, url, *rest in api.calls))
            self.assertIn("another-owner%3Afeature%2Fnew", api.calls[0][1])
            invitation = dict(id=12, repository={"full_name": config.owner + "/new-project", "owner": {"login": config.owner}},
                              inviter={"login": config.owner}, invitee={"login": config.bot}, permissions="write")
            self.assertTrue(accept_invitations.approved(invitation))
            access_only = copy.deepcopy(invitation)
            access_only["repository"]["full_name"] = config.owner + "/existing-project"
            self.assertTrue(accept_invitations.approved(access_only))
            access_only["permissions"] = "admin"
            self.assertFalse(accept_invitations.approved(access_only))
        del doc["resources"]["newGrant"]
        del doc["resources"]["newRepo"]
        del doc["resources"]["accessOnlyGrant"]
        with patch.object(deployment, "current", return_value=deployment.parse(doc)):
            self.assertFalse(accept_invitations.approved(invitation))
            access_only["permissions"] = "write"
            self.assertFalse(accept_invitations.approved(access_only))
        doc["resources"] = {k: r for k, r in doc["resources"].items() if r["type"] != deployment.COLLABORATOR}
        del doc["variables"]["agentLogin"]
        del doc["variables"]["agentId"]
        with patch.object(deployment, "current", return_value=deployment.parse(doc)), contextlib.redirect_stdout(io.StringIO()):
            api = Mock()
            self.assertEqual(accept_invitations.accept({}, api), 0)
            api.assert_not_called()

    def test_secretless_outputs_and_fork_guard(self):
        import os
        import tempfile
        config = deployment.parse(config_fixture.document())
        env = environment()
        env.update(GITHUB_REPOSITORY=config.full_repository, GITHUB_REPOSITORY_OWNER=config.owner,
                   GITHUB_REF=config.apply_ref)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "outputs"
            env["GITHUB_OUTPUT"] = str(output)
            with patch.object(deployment, "current", return_value=config), patch.dict(os.environ, env, clear=True):
                deployment.main()
                values = dict(line.split("=", 1) for line in output.read_text().splitlines())
                self.assertEqual(set(values), {"owner", "repository", "branch", "environment", "command", "has_grants"})
                self.assertEqual(values["command"], "up")
                self.assertEqual(values["environment"], config.environment)
                output.unlink()
                os.environ["GITHUB_REF"] = "refs/heads/topic"
                deployment.main()
                self.assertIn("command=preview", output.read_text())
                output.unlink()
                os.environ["GITHUB_REPOSITORY_OWNER"] = "fork-kept-upstream-config"
                with self.assertRaises(ValueError):
                    deployment.main()
                self.assertFalse(output.exists())

    def test_secretless_workflow_has_no_privileged_escape(self):
        import validate
        doc = validate.load(deployment.ROOT / ".github/workflows/configuration.yml")
        validate.public_configuration_workflow(doc)
        mutations = [
            lambda d: d.update(permissions={"contents": "write"}),
            lambda d: d["jobs"]["configuration"].update(environment="premature-secrets"),
            lambda d: d["jobs"]["configuration"]["steps"][0]["with"].update(ref="${{ github.ref }}"),
            lambda d: d["jobs"]["configuration"]["steps"][1].update(run="pip install PyYAML"),
            lambda d: d["jobs"]["configuration"]["steps"][2]["env"].update(TOKEN="${{ secrets.OWNER_PAT }}"),
        ]
        for mutate in mutations:
            candidate = copy.deepcopy(doc)
            mutate(candidate)
            with self.assertRaises(ValueError):
                validate.public_configuration_workflow(candidate)

    def test_general_property_expressions_remain_native(self):
        import json
        import validate
        doc = deployment.load(deployment.ROOT / "Pulumi.yaml")
        repository = next(r for r in doc["resources"].values() if r["type"] == deployment.REPOSITORY)
        repository["properties"]["description"] = {"fn::join": ["-", ["arbitrary", "${native.value}"]]}
        repository["properties"]["allowAutoMerge"] = "${nativeMergePolicy}"
        deployment.parse(doc)
        schema = json.loads((deployment.ROOT / ".cache/github-schema.json").read_text())
        validate.project(doc, schema)

    def test_rejected_metadata(self):
        original = config_fixture.document()
        mutations = [
            lambda d: d["variables"].update(deploymentOwner="bad/name"),
            lambda d: d["variables"].update(controlRepository="${missing}"),
            lambda d: d["variables"].update(agentId="0"),
            lambda d: d["variables"].update(applyBranch="bad..branch"),
            lambda d: d["variables"].update(approvalEnvironment="bad\noutput=x"),
            lambda d: d["resources"]["github"]["properties"].update(owner="other"),
            lambda d: d["resources"]["alpha"]["options"].update(provider="${other}"),
            lambda d: d["resources"]["beta"]["properties"].update(name="sample-a"),
            lambda d: d["resources"]["alphaGrant"]["properties"].update(repository="${missing.name}"),
            lambda d: d["resources"]["alphaGrant"]["properties"].update(username="other"),
            lambda d: d["resources"]["alphaGrant"]["properties"].update(permission="admin"),
            lambda d: d["resources"].update(duplicate=copy.deepcopy(d["resources"]["alphaGrant"])),
        ]
        for mutate in mutations:
            doc = copy.deepcopy(original)
            mutate(doc)
            with self.subTest(mutation=mutate), self.assertRaises(ValueError):
                deployment.parse(doc)
        for raw in ("key: a\nkey: b\n", "a: &a value\nb: *a\n"):
            with self.assertRaises(ValueError):
                deployment.yaml.load(raw, Loader=deployment.UniqueLoader)
