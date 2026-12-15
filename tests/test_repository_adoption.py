"""Root adoption contract, not restrictions on the general YAML validator."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import validate


class RepositoryAdoptionTests(unittest.TestCase):
    def test_loader_rejects_aliases_before_they_are_resolved(self):
        document = "first: &settings\n  - hasWiki\nsecond: *settings\n"
        with self.assertRaisesRegex(ValueError, "YAML aliases are not supported"):
            validate.yaml.load(document, Loader=validate.UniqueLoader)
        # Literal '*' inside a scalar is not an alias node.
        self.assertEqual(validate.yaml.load("pattern: '*'", Loader=validate.UniqueLoader),
                         {"pattern": "*"})

    def setUp(self):
        self.resources = validate.load(ROOT / "Pulumi.yaml")["resources"]
        self.repositories = {
            key: value for key, value in self.resources.items()
            if value["type"] == "github:index/repository:Repository"
        }
        self.owned = {"name", "allowAutoMerge", "allowSquashMerge",
                      "allowMergeCommit", "allowRebaseMerge"}

    def test_scope_tracks_every_managed_grant_and_self(self):
        grants = {r["properties"]["repository"] for r in self.resources.values()
                  if r["type"] == "github:index/repositoryCollaborator:RepositoryCollaborator"}
        names = [r["properties"]["name"] for r in self.repositories.values()]
        self.assertEqual(set(names), grants | {"repo-ops"})
        self.assertEqual(len(names), len(set(names)), "Duplicate repository adoption")

    def test_stable_ids_matching_imports_and_observed_baselines(self):
        # auto, squash, merge, rebase: deliberately NOT the final policy yet.
        expected = {
            "repoOpsRepository": ("repo-ops", "true", "true", "false", "false"),
            "ghAgenticWorkflowsRepository": ("gh-agentic-workflows", "false", "true", "false", "false"),
            "githubUltimateRepository": ("github-ultimate", "false", "true", "false", "false"),
            "workspaceNuggetsRepository": ("workspace-nuggets", "false", "true", "true", "true"),
        }
        self.assertEqual(set(self.repositories), set(expected))
        for logical_id, values in expected.items():
            with self.subTest(logical_id=logical_id):
                resource = self.repositories[logical_id]
                props, options = resource["properties"], resource["options"]
                self.assertEqual(set(props), self.owned)
                self.assertEqual(tuple(props[k] for k in (
                    "name", "allowAutoMerge", "allowSquashMerge", "allowMergeCommit", "allowRebaseMerge")), values)
                self.assertEqual(set(options), {"provider", "protect", "import", "ignoreChanges"})
                self.assertEqual(options["import"], props["name"])
                self.assertEqual(options["provider"], "${github}")
                self.assertEqual(options["protect"], "true")

    def test_ignore_boundary_covers_exact_pinned_schema_complement(self):
        schema = json.loads((ROOT / ".cache/github-schema.json").read_text())
        inputs = set(schema["resources"]["github:index/repository:Repository"]["inputProperties"])
        # Review additions/removals/renames even if someone changes the provider pin.
        reviewed_inputs = set("""
            name allowAutoMerge allowSquashMerge allowMergeCommit allowRebaseMerge
            allowUpdateBranch archiveOnDestroy archived autoInit defaultBranch
            deleteBranchOnMerge description gitignoreTemplate hasDiscussions
            hasDownloads hasIssues hasProjects hasWiki homepageUrl
            ignoreVulnerabilityAlertsDuringRead isTemplate licenseTemplate
            mergeCommitMessage mergeCommitTitle pages private securityAndAnalysis
            squashMergeCommitMessage squashMergeCommitTitle template topics visibility
            vulnerabilityAlerts webCommitSignoffRequired
        """.split())
        self.assertEqual(inputs, reviewed_inputs, "Schema changed: review repository input ownership")
        self.assertEqual(len(inputs), 34)
        for logical_id, resource in self.repositories.items():
            with self.subTest(logical_id=logical_id):
                ignored = resource["options"]["ignoreChanges"]
                self.assertIsInstance(ignored, list)
                self.assertEqual(len(ignored), 29)
                self.assertEqual(len(ignored), len(set(ignored)), "Duplicate ignore path")
                self.assertEqual(set(ignored), inputs - self.owned,
                                 "Ignore paths must be exact input names, never wildcards or owned fields")


if __name__ == "__main__":
    unittest.main()
