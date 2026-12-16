"""Generic adoption boundaries and new-creation regression checks."""
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import validate
from compile_repositories import compile_program
from provider_schema import load_schema


class RepositoryAdoptionTests(unittest.TestCase):
    def test_loader_rejects_aliases_before_they_are_resolved(self):
        document = "first: &settings\n  - hasWiki\nsecond: *settings\n"
        with self.assertRaisesRegex(ValueError, "YAML aliases are not supported"):
            validate.yaml.load(document, Loader=validate.UniqueLoader)
        # Literal '*' inside a scalar is not an alias node.
        self.assertEqual(validate.yaml.load("pattern: '*'", Loader=validate.UniqueLoader),
                         {"pattern": "*"})

    def setUp(self):
        self.resources = validate.yaml.load(compile_program(
            (ROOT / "Pulumi.yaml").read_text(), load_schema()), Loader=validate.UniqueLoader)["resources"]
        self.repositories = {
            key: value for key, value in self.resources.items()
            if value["type"] == "github:index/repository:Repository"
        }

    def test_metadata_and_inventory_are_valid_without_fixed_contract(self):
        config = validate.deployment.parse(validate.load(ROOT / "Pulumi.yaml"))
        self.assertEqual(len(config.repositories.values()), len(set(config.repositories.values())))

    def test_new_repository_example_can_be_added_to_the_same_project(self):
        doc = validate.load(ROOT / "Pulumi.yaml")
        example = validate.load(ROOT / "examples/new-repository.yaml")
        doc["resources"].update(example)
        schema = json.loads((ROOT / ".cache/github-schema.json").read_text())
        validate.project(doc, schema)
        resource = example["newRepositoryExample"]
        self.assertNotIn("import", resource["options"])
        self.assertNotIn("ignoreChanges", resource["options"])
        self.assertIn(resource["properties"]["visibility"], ("public", "private"))
        self.assertIn(resource["properties"]["autoInit"], ("true", "false"))
        self.assertEqual(resource["options"]["protect"], "true")
        unsafe = copy.deepcopy(doc)
        unsafe["resources"]["newRepositoryExample"]["options"]["protect"] = "false"
        with self.assertRaisesRegex(ValueError, "Protect and explicit provider"):
            validate.project(unsafe, schema)

    def test_ignore_boundary_covers_exact_pinned_schema_complement(self):
        schema = json.loads((ROOT / ".cache/github-schema.json").read_text())
        inputs = set(schema["resources"]["github:index/repository:Repository"]["inputProperties"])
        for logical_id, resource in self.repositories.items():
            with self.subTest(logical_id=logical_id):
                ignored = resource["options"]["ignoreChanges"]
                self.assertIsInstance(ignored, list)
                self.assertEqual(len(ignored), len(set(ignored)), "Duplicate ignore path")
                self.assertEqual(set(ignored), inputs - set(resource["properties"]),
                                 "Ignore paths must be exact input names, never wildcards or owned fields")


if __name__ == "__main__":
    unittest.main()
