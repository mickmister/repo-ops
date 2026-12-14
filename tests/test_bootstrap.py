import contextlib
import copy
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import bootstrap
import validate
import test_foundation


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        fixture = test_foundation.GuardTests()
        fixture.setUp()
        self.env = dict(fixture.env, GITHUB_EVENT_NAME="workflow_dispatch", EVENT_DELETED="null",
                        PATH="/usr/bin", AGENT_GITHUB_PAT="agent-secret")
        del self.env["PULUMI_COMMAND"]
        self.head = lambda url: fixture.head(self.env)
        self.calls = []

    def run_cli(self, argv, **kwargs):
        self.calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, b"v3.153.1\n", b"private diagnostic")

    def invoke(self, run=None, fetch=None):
        self.log = io.StringIO()
        with contextlib.redirect_stdout(self.log), contextlib.redirect_stderr(self.log):
            return bootstrap.initialize(self.env, fetch or self.head, run or self.run_cli)

    def test_exact_success_and_isolated_credentials(self):
        self.assertEqual(self.invoke(), 0)
        self.assertEqual([c[0] for c in self.calls], [
            ["pulumi", "version"],
            ["pulumi", "login", self.env["PULUMI_BACKEND_URL"], "--non-interactive"],
            ["pulumi", "stack", "init", "--stack", "prod", "--secrets-provider", "passphrase", "--non-interactive"],
        ])
        for _, kwargs in self.calls:
            self.assertTrue(kwargs["capture_output"])
            self.assertEqual(kwargs["timeout"], 120)
            cli_env = kwargs["env"]
            self.assertFalse(any("TOKEN" in key or "GITHUB" in key for key in cli_env))
            self.assertNotIn("test", [v for k, v in cli_env.items() if k not in (
                "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "PULUMI_CONFIG_PASSPHRASE")])
            self.assertEqual(cli_env["AWS_EC2_METADATA_DISABLED"], "true")
            self.assertFalse(Path(cli_env["PULUMI_HOME"]).exists())
        for private in ("private diagnostic", self.env["PULUMI_BACKEND_URL"], "agent-secret"):
            self.assertNotIn(private, self.log.getvalue())

    def test_push_and_dispatch_on_main_and_nested_branches(self):
        for event, deleted in (("push", "false"), ("workflow_dispatch", "null")):
            for ref in ("refs/heads/main", "refs/heads/topic/deep/bootstrap"):
                with self.subTest(event=event, ref=ref):
                    self.env.update(GITHUB_EVENT_NAME=event, EVENT_DELETED=deleted, GITHUB_REF=ref)
                    self.calls = []
                    self.assertEqual(self.invoke(), 0)
                    self.assertEqual([call[0][1] for call in self.calls], ["version", "login", "stack"])
                    self.assertEqual(self.calls[-1][0][2], "init")

    def test_rejected_events_and_tags_never_fetch_or_reach_cli(self):
        original = self.env.copy()
        cases = [
            {"GITHUB_EVENT_NAME": "push", "EVENT_DELETED": deleted}
            for deleted in ("true", "null", "", "False")
        ] + [
            {"GITHUB_EVENT_NAME": event} for event in ("pull_request", "pull_request_target", "schedule")
        ] + [
            {"GITHUB_EVENT_NAME": event, "EVENT_DELETED": deleted, "GITHUB_REF": "refs/tags/v1"}
            for event, deleted in (("push", "false"), ("workflow_dispatch", "null"))
        ] + [{"EVENT_DELETED": "false"}]
        for case in cases:
            with self.subTest(case=case):
                self.env = dict(original, **case)
                fetch = Mock()
                self.assertEqual(self.invoke(fetch=fetch), 1)
                fetch.assert_not_called()
                self.assertEqual(self.calls, [])

    def test_reviewed_non_main_dispatch_and_override_isolation(self):
        self.env.update(GITHUB_REF="refs/heads/topic/新#100%", AWS_PROFILE="untrusted",
                        AWS_SESSION_TOKEN="untrusted", PULUMI_ACCESS_TOKEN="untrusted",
                        PULUMI_DEBUG_COMMANDS="true", AWS_ENDPOINT_URL="https://untrusted.invalid")
        urls = []
        self.assertEqual(self.invoke(fetch=lambda url: urls.append(url) or self.head(url)), 0)
        self.assertTrue(urls[0].endswith("heads/topic/%E6%96%B0%23100%25"))
        for _, kwargs in self.calls:
            for key in ("AWS_PROFILE", "AWS_SESSION_TOKEN", "PULUMI_ACCESS_TOKEN",
                        "PULUMI_DEBUG_COMMANDS", "AWS_ENDPOINT_URL"):
                self.assertNotIn(key, kwargs["env"])

    def test_no_pat_required(self):
        del self.env["GITHUB_TOKEN"]
        del self.env["AGENT_GITHUB_PAT"]
        self.assertEqual(self.invoke(), 0)

    def test_invalid_inputs_never_reach_cli(self):
        original = self.env.copy()
        for key in ("R2_ACCOUNT_ID", "PULUMI_BACKEND_URL", "PULUMI_STACK", "AWS_REGION",
                    "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "PULUMI_CONFIG_PASSPHRASE", "GH_READ_TOKEN"):
            for value in (None, "", " \n"):
                self.env = original.copy()
                if value is None:
                    del self.env[key]
                else:
                    self.env[key] = value
                with self.subTest(key=key, value=value):
                    self.assertEqual(self.invoke(), 1)
                    self.assertEqual(self.calls, [])
        for key, value in (("R2_ACCOUNT_ID", "b" * 32), ("AWS_REGION", "us-east-1"),
                           ("PULUMI_BACKEND_URL", "https://private.invalid"),
                           ("GITHUB_EVENT_NAME", "pull_request"), ("GITHUB_REF", "refs/tags/main"),
                           ("GITHUB_REPOSITORY", "wrong/repo"), ("GITHUB_REPOSITORY_OWNER", "wrong"),
                           ("PULUMI_COMMAND", "init")):
            self.env = dict(original, **{key: value})
            with self.subTest(key=key):
                self.assertEqual(self.invoke(), 1)
                self.assertEqual(self.calls, [])

    def test_stale_and_failed_head_never_reach_cli(self):
        for fetch in (lambda url: {}, Mock(side_effect=RuntimeError("private API error"))):
            self.assertEqual(self.invoke(fetch=fetch), 1)
            self.assertEqual(self.calls, [])
            self.assertNotIn("private API error", self.log.getvalue())

    def test_each_cli_failure_stops_and_hides_output(self):
        for stage in ("version", "login", "init"):
            for failure in ("returncode", "timeout", "exception", "version-mismatch"):
                self.calls = []
                def run(argv, **kwargs):
                    result = self.run_cli(argv, **kwargs)
                    current = "init" if argv[1] == "stack" else argv[1]
                    if current == stage:
                        if failure == "timeout":
                            raise subprocess.TimeoutExpired(argv, 120, output=b"secret output")
                        if failure == "exception":
                            raise OSError("secret error")
                        if failure == "version-mismatch":
                            result.stdout = b"v3.999.0"
                            if stage != "version":
                                result.returncode = 1
                        else:
                            result.returncode = 1
                            result.stderr = b"stack already exists: secret stack"
                    return result
                with self.subTest(stage=stage, failure=failure):
                    self.assertEqual(self.invoke(run=run), 1)
                    self.assertEqual(len(self.calls), ("version", "login", "init").index(stage) + 1)
                    self.assertIn("stopped at " + stage, self.log.getvalue())
                    self.assertNotIn("secret", self.log.getvalue())
                    if stage == "init":
                        self.assertIn("already exist", self.log.getvalue())


class BootstrapStaticTests(unittest.TestCase):
    def test_workflow_mutations(self):
        original = validate.load(ROOT / ".github/workflows/initialize-stack.yml")
        validate.bootstrap_workflow(original)
        mutations = [
            lambda d: d["on"].pop("push"),
            lambda d: d["on"].update(push={}),
            lambda d: d["on"].update(push={"branches": ["main"]}),
            lambda d: d["on"]["push"].update(tags=["**"]),
            lambda d: d["on"].pop("workflow_dispatch"),
            lambda d: d["on"].update(pull_request={}),
            lambda d: d["on"].update(schedule=[]),
            lambda d: d["on"].update(workflow_dispatch={"inputs": {"stack": {}}}),
            lambda d: d["permissions"].update(contents="write"),
            lambda d: d["concurrency"].update(group="other"),
            lambda d: d["concurrency"].update({"cancel-in-progress": "true"}),
            lambda d: d["jobs"]["initialize"].update(environment="other"),
            lambda d: d["jobs"]["initialize"].update({"if": "true"}),
            lambda d: d["jobs"]["initialize"].update({
                "if": d["jobs"]["initialize"]["if"].replace(" && github.event.deleted == false", "")}),
            lambda d: d["jobs"]["initialize"].update({
                "if": d["jobs"]["initialize"]["if"].replace("startsWith(github.ref, 'refs/heads/')", "true")}),
            lambda d: d["jobs"]["initialize"].update({
                "if": d["jobs"]["initialize"]["if"].replace("'workflow_dispatch'", "'pull_request'")}),
            lambda d: d["jobs"]["initialize"].update({"timeout-minutes": "100"}),
            lambda d: d["jobs"]["initialize"].update({"runs-on": "self-hosted"}),
            lambda d: d["jobs"]["initialize"].update(env={"GITHUB_TOKEN": "${{ secrets.REPO_OPS_PAT }}"}),
        ]
        for mutation in mutations:
            doc = copy.deepcopy(original)
            mutation(doc)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate.bootstrap_workflow(doc)
        steps = original["jobs"]["initialize"]["steps"]
        for index, step in enumerate(steps):
            changes = [{"if": "always()"}, {"continue-on-error": "true"}]
            for key in step:
                if key not in ("with", "env"):
                    changes.append({key: "bypass"})
            for change in changes:
                doc = copy.deepcopy(original)
                doc["jobs"]["initialize"]["steps"][index].update(change)
                with self.subTest(index=index, change=change), self.assertRaises(ValueError):
                    validate.bootstrap_workflow(doc)
            for field in ("with", "env"):
                for key in step.get(field, {}):
                    doc = copy.deepcopy(original)
                    doc["jobs"]["initialize"]["steps"][index][field][key] = "wrong"
                    with self.subTest(index=index, key=key), self.assertRaises(ValueError):
                        validate.bootstrap_workflow(doc)
        for key in ("command", "stack-name", "upsert", "cloud-url"):
            doc = copy.deepcopy(original)
            doc["jobs"]["initialize"]["steps"][1]["with"][key] = "unwanted"
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate.bootstrap_workflow(doc)
        for key in ("GITHUB_TOKEN", "AGENT_GITHUB_PAT"):
            doc = copy.deepcopy(original)
            doc["jobs"]["initialize"]["steps"][2]["env"][key] = "${{ secrets.REPO_OPS_PAT }}"
            with self.assertRaises(ValueError):
                validate.bootstrap_workflow(doc)
        for mutate in (lambda s: s.reverse(), lambda s: s.pop(), lambda s: s.append({"run": "pulumi up"})):
            doc = copy.deepcopy(original)
            mutate(doc["jobs"]["initialize"]["steps"])
            with self.assertRaises(ValueError):
                validate.bootstrap_workflow(doc)

    def test_install_only_matches_pinned_source(self):
        # Public upstream fixtures at the action SHA, not runtime downloads.
        fixtures = ROOT / "tests/fixtures"
        for name, digest in {
            "action-config.ts": "dcfe9fa5492a58711f5edf4fb86e11b68a36e822f00eda5a3057409af493e614",
            "action-main.ts": "b4b658f649941aa78219b2dcc1bebbd3d86d67d084605a1aa73343eab0ed86b5",
        }.items():
            self.assertEqual(hashlib.sha256((fixtures / name).read_bytes()).hexdigest(), digest)
        config = (fixtures / "action-config.ts").read_text()
        installation = config.split("export const installationConfig = rt.Record({", 1)[1].split("});", 1)[0]
        self.assertIn("command: rt.Undefined", installation)
        self.assertIn("pulumiVersion: rt.String", installation)
        self.assertNotIn("stack", installation)
        self.assertIn("command: getInput('command') || undefined", config)
        main = (fixtures / "action-main.ts").read_text()
        self.assertIn("if (downloadConfig.success) {\n    await installOnly(downloadConfig.value);", main)
        self.assertIn("return;\n  }", main)
        self.assertIn("await pulumiCli.downloadCli(config.pulumiVersion);", main)
        doc = validate.load(ROOT / ".github/workflows/initialize-stack.yml")
        self.assertEqual(doc["jobs"]["initialize"]["steps"][1]["with"], {"pulumi-version": "3.153.1"})


if __name__ == "__main__":
    unittest.main()
