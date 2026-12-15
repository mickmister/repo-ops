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
    need(doc["on"]["push"] == {"branches": ["**"]}, "All branch pushes, no tags")
    need(doc["on"]["workflow_dispatch"] == "", "No dispatch mode inputs")
    need(doc["permissions"] == {"contents": "read", "pull-requests": "write"}, "Minimal reporting token")
    need(doc["concurrency"] == {"group": "repo-ops-admin-apply", "cancel-in-progress": "false"}, "Serial non-cancelling Pulumi operations")
    need(set(doc["jobs"]) == {"apply"}, "Unexpected privileged job")
    job = doc["jobs"]["apply"]
    need(job["environment"] == "repo-ops-admin", "Missing environment")
    guard = " ".join(job["if"].split())
    need(guard == "github.repository == 'mickmister/repo-ops' && github.repository_owner == 'mickmister' && startsWith(github.ref, 'refs/heads/') && (github.event_name == 'workflow_dispatch' || (github.event_name == 'push' && github.event.deleted == false))", "Job guard changed")
    routing = "up"
    need(job["name"] == "Apply", "Clear operation display")
    need(job["timeout-minutes"] == "30", "Bounded timeout")
    steps = job["steps"]
    need(set(doc) == {"name", "on", "permissions", "concurrency", "jobs"}, "Unexpected workflow field")
    need(set(job) == {"name", "if", "environment", "runs-on", "timeout-minutes", "steps"}, "Unexpected job field")
    need(job["runs-on"] == "ubuntu-24.04", "Runner changed")
    need(len(steps) == 5, "Unexpected privileged steps")
    checkout, preflight, action, report, acceptance = steps
    need(acceptance == dict(acceptance_step("Accept approved bot invitations after successful apply"),
         **{"if": "${{ success() && steps.pulumi.outcome == 'success' }}"}),
         "Exact success-dependent isolated acceptance required")
    need(checkout == {"uses": CHECKOUT, "with": {"ref": "${{ github.sha }}", "persist-credentials": "false"}}, "Checkout safety")
    # No conditions or continue-on-error: implicit success() blocks the action on failure.
    need(set(preflight) == {"name", "env", "run"}, "Unexpected preflight field")
    need(set(action) == {"name", "id", "env", "uses", "with"} and action["id"] == "pulumi", "Unexpected action field")
    need(preflight["run"] == "python3 scripts/preflight.py", "Mandatory post-approval preflight")
    common_env = {
        "PULUMI_BACKEND_URL": "${{ secrets.PULUMI_BACKEND_URL }}",
        "R2_ACCOUNT_ID": "${{ secrets.R2_ACCOUNT_ID }}",
        "AWS_REGION": "auto",
        "AWS_ACCESS_KEY_ID": "${{ secrets.STATE_ACCESS_KEY_ID }}",
        "AWS_SECRET_ACCESS_KEY": "${{ secrets.STATE_SECRET_ACCESS_KEY }}",
        "PULUMI_CONFIG_PASSPHRASE": "${{ secrets.PULUMI_CONFIG_PASSPHRASE }}",
        "GITHUB_TOKEN": "${{ secrets.REPO_OPS_PAT }}",
    }
    need(preflight["env"] == dict(common_env,
         PULUMI_COMMAND=routing, EVENT_DELETED="${{ toJSON(github.event.deleted) }}",
         GH_READ_TOKEN="${{ github.token }}", PULUMI_STACK="${{ secrets.PULUMI_STACK }}"),
         "Exact preflight secret wiring required")
    need(action["uses"] == PULUMI, "Official action pin")
    need(action["with"] == {"command": routing, "pulumi-version": "3.153.1", "cloud-url": "${{ secrets.PULUMI_BACKEND_URL }}", "stack-name": "${{ secrets.PULUMI_STACK }}", "upsert": "false", "refresh": "true", "diff": "true", "color": "never", "suppress-outputs": "true", "comment-on-pr": "false", "comment-on-summary": "false"}, "Fail-closed apply options")
    need(action["env"] == dict(common_env, GITHUB_OWNER="mickmister", PULUMI_SKIP_UPDATE_CHECK="true"), "Exact action secret wiring required")
    report_env = {k: v for k, v in common_env.items() if k not in ("GITHUB_TOKEN", "AWS_REGION")}
    report_env.update(
        GH_COMMENT_TOKEN="${{ github.token }}", PREVIEW_OUTCOME="${{ steps.pulumi.outcome }}",
        EVENT_DELETED="${{ toJSON(github.event.deleted) }}",
        REDACT_REPO_OPS_PAT="${{ secrets.REPO_OPS_PAT }}", PULUMI_STACK="${{ secrets.PULUMI_STACK }}")
    need(set(report) == {"name", "if", "env", "run"}, "Unexpected reporting field")
    need(report["if"] == "false", "Preview reporting disabled during all-branch applies")
    report_run = ("python3 scripts/preview_comment.py <<'REPO_OPS_PREVIEW_JSON'\n"
                  "${{ toJSON(steps.pulumi.outputs.output || '') }}\nREPO_OPS_PREVIEW_JSON\n")
    need(report["env"] == report_env and report["run"] == report_run, "Exact isolated JSON-stdin reporting wiring required")


def acceptance_step(name):
    return {"name": name, "env": {
        "AGENT_GITHUB_PAT": "${{ secrets.AGENT_GITHUB_PAT }}",
        "GH_READ_TOKEN": "${{ github.token }}",
        "EVENT_DELETED": "${{ toJSON(github.event.deleted) }}",
    }, "run": "python3 scripts/accept_invitations.py"}


def acceptance_workflow(doc):
    expected = {
        "name": "Accept invitations", "on": {"workflow_dispatch": ""},
        "permissions": {"contents": "read"},
        "concurrency": {"group": "repo-ops-admin-apply", "cancel-in-progress": "false"},
        "jobs": {"accept": {
            "name": "Accept approved bot invitations only",
            "if": ("github.repository == 'mickmister/repo-ops' && "
                   "github.repository_owner == 'mickmister' && "
                   "startsWith(github.ref, 'refs/heads/') && "
                   "github.event_name == 'workflow_dispatch'"),
            "environment": "repo-ops-admin", "runs-on": "ubuntu-24.04",
            "timeout-minutes": "10", "steps": [
                {"uses": CHECKOUT, "with": {"ref": "${{ github.sha }}", "persist-credentials": "false"}},
                acceptance_step("Accept approved bot invitations only"),
            ],
        }},
    }
    actual = copy.deepcopy(doc)
    actual["jobs"]["accept"]["if"] = " ".join(actual["jobs"]["accept"]["if"].split())
    need(actual == expected, "Unsafe acceptance-only workflow")


def bootstrap_workflow(doc):
    # Exact shape rejects extra triggers, credentials, outputs and failure bypasses.
    storage = {
        "EVENT_DELETED": "${{ toJSON(github.event.deleted) }}",
        "GH_READ_TOKEN": "${{ github.token }}",
        "PULUMI_BACKEND_URL": "${{ secrets.PULUMI_BACKEND_URL }}",
        "PULUMI_STACK": "${{ secrets.PULUMI_STACK }}",
        "R2_ACCOUNT_ID": "${{ secrets.R2_ACCOUNT_ID }}",
        "AWS_REGION": "auto",
        "AWS_ACCESS_KEY_ID": "${{ secrets.STATE_ACCESS_KEY_ID }}",
        "AWS_SECRET_ACCESS_KEY": "${{ secrets.STATE_SECRET_ACCESS_KEY }}",
        "PULUMI_CONFIG_PASSPHRASE": "${{ secrets.PULUMI_CONFIG_PASSPHRASE }}",
    }
    expected = {
        "name": "Initialize stack", "on": {"workflow_dispatch": ""},
        "permissions": {"contents": "read"},
        "concurrency": {"group": "repo-ops-admin-apply", "cancel-in-progress": "false"},
        "jobs": {"initialize": {
            "name": "Initialize empty stack only",
            "if": ("github.repository == 'mickmister/repo-ops' && "
                   "github.repository_owner == 'mickmister' && "
                   "startsWith(github.ref, 'refs/heads/') && "
                   "github.event_name == 'workflow_dispatch'"),
            "environment": "repo-ops-admin", "runs-on": "ubuntu-24.04",
            "timeout-minutes": "10",
            "steps": [
                {"uses": CHECKOUT, "with": {"ref": "${{ github.sha }}", "persist-credentials": "false"}},
                {"name": "Install pinned CLI only", "uses": PULUMI,
                 "with": {"pulumi-version": "3.153.1"}},
                {"name": "Validate current branch and initialize empty stack only",
                 "env": storage, "run": "python3 scripts/bootstrap.py"},
            ],
        }},
    }
    actual = copy.deepcopy(doc)
    actual["jobs"]["initialize"]["if"] = " ".join(actual["jobs"]["initialize"]["if"].split())
    need(actual == expected, "Unsafe stack initialization workflow")


def main():
    raw = (ROOT / ".cache/github-schema.json").read_bytes()
    need(hashlib.sha256(raw).hexdigest() == SCHEMA_SHA256, "Run scripts/fetch-validation.sh for pinned provider schema")
    schema = json.loads(raw)
    project(load(ROOT / "Pulumi.yaml"), schema)
    project(load(ROOT / "examples/disposable/Pulumi.yaml"), schema)
    workflow(load(ROOT / ".github/workflows/apply.yml"))
    bootstrap_workflow(load(ROOT / ".github/workflows/initialize-stack.yml"))
    acceptance_workflow(load(ROOT / ".github/workflows/accept-invitations.yml"))
    print("Bounded native-YAML/provider-schema and workflow checks passed.")


if __name__ == "__main__":
    main()
