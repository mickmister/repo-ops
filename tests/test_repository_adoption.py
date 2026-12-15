"""Root merge-policy contract, not restrictions on the general YAML validator."""
import copy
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
        references = {"${" + key + ".name}": r["properties"]["name"]
                      for key, r in self.repositories.items()}
        grants = {references.get(r["properties"]["repository"], r["properties"]["repository"])
                  for r in self.resources.values()
                   if r["type"] == "github:index/repositoryCollaborator:RepositoryCollaborator"}
        names = [r["properties"]["name"] for r in self.repositories.values()]
        self.assertTrue(grants | {"repo-ops"} <= set(names),
                        "Every managed grant must have a corresponding repository")
        self.assertEqual(len(names), len(set(names)), "Duplicate repository adoption")

    def test_stable_ids_and_final_merge_policy_without_imports(self):
        # auto, squash, merge, rebase: the same policy on every managed repository.
        expected = {
            "repoOpsRepository": ("repo-ops", "true", "true", "false", "false"),
            "ghAgenticWorkflowsRepository": ("gh-agentic-workflows", "true", "true", "false", "false"),
            "githubUltimateRepository": ("github-ultimate", "true", "true", "false", "false"),
            "workspaceNuggetsRepository": ("workspace-nuggets", "true", "true", "false", "false"),
        }
        self.assertTrue(set(expected) <= set(self.repositories), "Existing repository IDs must remain stable")
        for logical_id, values in expected.items():
            with self.subTest(logical_id=logical_id):
                resource = self.repositories[logical_id]
                props, options = resource["properties"], resource["options"]
                self.assertEqual(set(props), self.owned)
                self.assertEqual(tuple(props[k] for k in (
                    "name", "allowAutoMerge", "allowSquashMerge", "allowMergeCommit", "allowRebaseMerge")), values)
                self.assertEqual(set(options), {"provider", "protect", "ignoreChanges"})
                self.assertEqual(options["provider"], "${github}")
                self.assertEqual(options["protect"], "true")

    def test_every_managed_repository_has_the_merge_policy(self):
        for logical_id, resource in self.repositories.items():
            with self.subTest(logical_id=logical_id):
                props = resource["properties"]
                for key, value in (("allowAutoMerge", "true"), ("allowSquashMerge", "true"),
                                   ("allowMergeCommit", "false"), ("allowRebaseMerge", "false")):
                    self.assertEqual(props.get(key), value)
                self.assertFalse(set(resource["options"].get("ignoreChanges", [])) & self.owned,
                                 "Managed merge settings must not be ignored")

    def test_new_repository_example_can_be_added_to_the_same_project(self):
        doc = validate.load(ROOT / "Pulumi.yaml")
        example = validate.load(ROOT / "examples/new-repository.yaml")
        doc["resources"].update(example)
        schema = json.loads((ROOT / ".cache/github-schema.json").read_text())
        validate.project(doc, schema)
        resource = example["newRepositoryExample"]
        self.assertNotIn("import", resource["options"])
        self.assertNotIn("ignoreChanges", resource["options"])
        self.assertEqual(resource["properties"]["visibility"], "private")
        self.assertEqual(resource["options"]["protect"], "true")
        for key, value in (("allowAutoMerge", "true"), ("allowSquashMerge", "true"),
                           ("allowMergeCommit", "false"), ("allowRebaseMerge", "false")):
            self.assertEqual(resource["properties"][key], value)
        unsafe = copy.deepcopy(doc)
        unsafe["resources"]["newRepositoryExample"]["options"]["protect"] = "false"
        with self.assertRaisesRegex(ValueError, "Protect and explicit provider"):
            validate.project(unsafe, schema)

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
            if logical_id not in {"repoOpsRepository", "ghAgenticWorkflowsRepository",
                                  "githubUltimateRepository", "workspaceNuggetsRepository"}:
                continue  # Only adopted resources need the narrow legacy ownership boundary.
            with self.subTest(logical_id=logical_id):
                ignored = resource["options"]["ignoreChanges"]
                self.assertIsInstance(ignored, list)
                self.assertEqual(len(ignored), 29)
                self.assertEqual(len(ignored), len(set(ignored)), "Duplicate ignore path")
                self.assertEqual(set(ignored), inputs - self.owned,
                                 "Ignore paths must be exact input names, never wildcards or owned fields")


if __name__ == "__main__":
    unittest.main()
