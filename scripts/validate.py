#!/usr/bin/env python3
"""Bounded offline checks for this foundation, NOT a general Pulumi compiler."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import yaml

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_SHA256 = "85f5eeb018214e5253adf1d48e4508044ae8324cc83243b77a593c6134ca4d73"
CHECKOUT = "actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683"
PULUMI = "pulumi/actions@8582a9e8cc630786854029b4e09281acd6794b58"


class UniqueLoader(yaml.BaseLoader):
    pass


def mapping(loader, node):
    result = {}
    for key, value in node.value:
        k = loader.construct_object(key)
        if k in result:
            raise ValueError("Duplicate YAML key")
        result[k] = loader.construct_object(value)
    return result


UniqueLoader.add_constructor("tag:yaml.org,2002:map", mapping)


def load(path):
    return yaml.load(Path(path).read_text(), Loader=UniqueLoader)


def need(condition, message):
    if not condition:
        raise ValueError(message)


def schema_value(value, spec, schema):
    if isinstance(value, str) and "${" in value:
        return
    if "$ref" in spec:
        name = spec["$ref"].removeprefix("#/types/")
        need(name in schema["types"], "Unsupported schema reference")
        spec = schema["types"][name]
    kind = spec.get("type")
    if kind == "object" or "properties" in spec:
        need(isinstance(value, dict), "Expected object")
        props = spec.get("properties", {})
        need(not set(value) - set(props), "Unknown nested provider property")
        need(set(spec.get("required", [])) <= set(value), "Missing nested required property")
        for k, v in value.items():
            schema_value(v, props[k], schema)
    elif kind == "array":
        need(isinstance(value, list), "Expected array")
        for v in value:
            schema_value(v, spec["items"], schema)
    elif kind == "boolean":
        need(value in ("true", "false"), "Expected boolean")
    elif kind in ("integer", "number"):
        float(value)
    elif kind == "string":
        need(isinstance(value, str), "Expected string")


def project(doc, schema):
    need(doc["runtime"] == "yaml", "Native YAML required")
    need(not set(doc) - {"name", "runtime", "description", "config", "resources"}, "Unsupported project field")
    for name, resource in doc["resources"].items():
        need(not set(resource) - {"type", "options", "properties"}, "Unknown YAML resource field")
        options = resource.get("options", {})
        need(not set(options) - {"version", "provider", "protect", "dependsOn", "import", "ignoreChanges"}, "Unknown YAML option")
        token = resource["type"]
        spec = schema["provider"] if token == "pulumi:providers:github" else schema["resources"][token]
        props = resource.get("properties", {})
        need(not set(props) - set(spec["inputProperties"]), "Unknown provider input")
        need(set(spec.get("requiredInputs", [])) <= set(props), "Missing required provider input")
        for k, v in props.items():
            schema_value(v, spec["inputProperties"][k], schema)
        if token == "pulumi:providers:github":
            need(options.get("version") == "6.6.0" and props.get("owner") == "mickmister", "Provider scope/pin")
        else:
            need(options.get("protect") == "true" and options.get("provider") == "${github}", "Protect and explicit provider required")
        if "repositoryCollaborator" in token:
            need(props.get("permission") == "push", "Personal collaborator must use push")
        if token == "github:index/branchProtection:BranchProtection":
            for review in props.get("requiredPullRequestReviews", []):
                need(not {"restrictDismissals", "dismissalRestrictions"} & set(review),
                     "Review-dismissal restrictions are organization-only; omit for personal repositories")


def workflow(doc):
    need(set(doc["on"]) == {"push", "workflow_dispatch"}, "Privileged trigger")
    need(doc["on"]["push"] == {"branches": ["main"]}, "Exact main trigger")
    need(doc["permissions"] == {"contents": "read"}, "Minimal token")
    need(doc["concurrency"] == {"group": "repo-ops-admin-apply", "cancel-in-progress": "false"}, "Serial non-cancelling apply")
    need(set(doc["jobs"]) == {"apply"}, "Unexpected privileged job")
    job = doc["jobs"]["apply"]
    need(job["environment"] == "repo-ops-admin", "Missing environment")
    guard = " ".join(job["if"].split())
    need(guard == "github.repository == 'mickmister/repo-ops' && github.repository_owner == 'mickmister' && github.ref == 'refs/heads/main' && vars.REPO_OPS_ENABLED == 'true'", "Job guard changed")
    need(job["timeout-minutes"] == "30", "Bounded timeout")
    steps = job["steps"]
    need(len(steps) == 3, "Unexpected privileged steps")
    need(steps[0]["uses"] == CHECKOUT and steps[0]["with"] == {"ref": "${{ github.sha }}", "persist-credentials": "false"}, "Checkout safety")
    need(steps[1]["run"] == "python3 scripts/preflight.py", "Mandatory post-approval preflight")
    for key in ("REPO_OPS_ENABLED", "GH_READ_TOKEN", "PULUMI_BACKEND_URL", "PULUMI_STACK", "R2_ACCOUNT_ID", "AWS_REGION", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "PULUMI_CONFIG_PASSPHRASE", "GITHUB_TOKEN"):
        need(key in steps[1]["env"], "Preflight input absent")
    need(steps[2]["uses"] == PULUMI, "Official action pin")
    need(steps[2]["with"] == {"command": "up", "pulumi-version": "3.153.1", "cloud-url": "${{ vars.PULUMI_BACKEND_URL }}", "stack-name": "${{ vars.PULUMI_STACK }}", "upsert": "false", "refresh": "true", "comment-on-pr": "false", "comment-on-summary": "false"}, "Fail-closed apply options")
    need(steps[2]["env"]["GITHUB_TOKEN"] == "${{ secrets.REPO_OPS_PAT }}", "User authorized credential required")
    # Both consumers use the same canonical URL; never reconstruct an endpoint.
    for step in steps[1:]:
        for key, value in {
            "PULUMI_BACKEND_URL": "${{ vars.PULUMI_BACKEND_URL }}",
            "R2_ACCOUNT_ID": "${{ vars.R2_ACCOUNT_ID }}",
            "AWS_REGION": "auto",
            "AWS_ACCESS_KEY_ID": "${{ secrets.STATE_ACCESS_KEY_ID }}",
            "AWS_SECRET_ACCESS_KEY": "${{ secrets.STATE_SECRET_ACCESS_KEY }}",
        }.items():
            need(step["env"].get(key) == value, "Canonical R2 wiring changed")


def main():
    raw = (ROOT / ".cache/github-schema.json").read_bytes()
    need(hashlib.sha256(raw).hexdigest() == SCHEMA_SHA256, "Run scripts/fetch-validation.sh for pinned provider schema")
    schema = json.loads(raw)
    project(load(ROOT / "Pulumi.yaml"), schema)
    project(load(ROOT / "examples/disposable/Pulumi.yaml"), schema)
    workflow(load(ROOT / ".github/workflows/apply.yml"))
    print("Bounded native-YAML/provider-schema and workflow checks passed.")


if __name__ == "__main__":
    main()
