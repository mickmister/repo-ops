"""Strict public deployment metadata, not a Pulumi expression interpreter.

Only scalar variables, ${variable}, and exact ${repositoryLogicalId.name} in
collaborator targets are resolved. Other resource properties stay native YAML.
"""
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import yaml

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "github:index/repository:Repository"
COLLABORATOR = "github:index/repositoryCollaborator:RepositoryCollaborator"


class UniqueLoader(yaml.BaseLoader):
    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise ValueError("YAML aliases are not supported by the Pulumi YAML runtime")
        return super().compose_node(parent, index)


def mapping(loader, node):
    result = {}
    for key, value in node.value:
        k = loader.construct_object(key)
        if not isinstance(k, str) or k in result:
            raise ValueError("Duplicate or invalid YAML key")
        result[k] = loader.construct_object(value)
    return result


UniqueLoader.add_constructor("tag:yaml.org,2002:map", mapping)


class SupportedTagLoader(UniqueLoader):
    """Program parsing supports explicit !!str only on scalar nodes.

    Inspect events before resolution so implicit native scalars are unaffected.
    Mapping tags/unused anchors are not scalar tags and remain supported.
    """
    def compose_node(self, parent, index):
        event = self.peek_event()
        if isinstance(event, yaml.ScalarEvent) and event.tag not in (None, 'tag:yaml.org,2002:str'):
            raise ValueError('Unsupported explicit scalar tag; only !!str is supported')
        return super().compose_node(parent, index)


def load(path):
    return yaml.load(Path(path).read_text(), Loader=UniqueLoader)


def identity(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", value):
        raise ValueError("Invalid account identity")
    return value


def repo_name(value):
    if (not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", value)
            or value in (".", "..") or value.endswith(".git")):
        raise ValueError("Invalid repository name")
    return value


@dataclass(frozen=True)
class Deployment:
    owner: str
    control_repository: str
    apply_branch: str
    environment: str
    bot: str
    bot_id: int | None
    repositories: dict
    grants: frozenset

    @property
    def full_repository(self):
        return self.owner + "/" + self.control_repository

    @property
    def api(self):
        return "https://api.github.com/repos/" + self.full_repository

    @property
    def apply_ref(self):
        return "refs/heads/" + self.apply_branch


def parse(doc):
    variables = doc.get("variables", {})

    def scalar(value, seen=()):
        if not isinstance(value, str):
            raise ValueError("Expected scalar metadata")
        match = re.fullmatch(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", value)
        if match:
            key = match[1]
            if key in seen or key not in variables:
                raise ValueError("Unknown or cyclic scalar reference")
            return scalar(variables[key], (*seen, key))
        if "${" in value:
            raise ValueError("Unsupported metadata expression")
        return value

    def field(key, default=None):
        if key not in variables:
            if default is None:
                raise ValueError("Missing deployment variable: " + key)
            return default
        return scalar(variables[key], (key,))

    owner = identity(field("deploymentOwner"))
    control = repo_name(field("controlRepository"))
    branch = field("applyBranch")
    if subprocess.run(["git", "check-ref-format", "refs/heads/" + branch], capture_output=True).returncode:
        raise ValueError("Invalid apply branch")
    environment = field("approvalEnvironment")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,254}", environment):
        raise ValueError("Invalid approval environment")
    bot = field("agentLogin", "")
    bot_id = field("agentId", "")
    if bot:
        identity(bot)
        if bot.lower() == owner.lower() or not re.fullmatch(r"[1-9][0-9]*", bot_id):
            raise ValueError("Invalid bot identity")
    elif bot_id:
        raise ValueError("Bot ID requires login")
    resources = doc["resources"]
    providers = {k: r for k, r in resources.items() if r["type"] == "pulumi:providers:github"}
    if len(providers) != 1:
        raise ValueError("Exactly one scoped GitHub provider required")
    provider, resource = next(iter(providers.items()))
    if scalar(resource.get("properties", {}).get("owner")) != owner or resource.get("options", {}).get("version") != "6.6.0":
        raise ValueError("Inconsistent provider owner or version")
    repositories = {}
    for key, resource in resources.items():
        if resource["type"].startswith("github:") and resource.get("options", {}).get("provider") != "${" + provider + "}":
            raise ValueError("Inconsistent resource provider")
        if resource["type"] == REPOSITORY:
            repositories[key] = repo_name(scalar(resource["properties"].get("name")))
    names = [name.lower() for name in repositories.values()]
    if len(names) != len(set(names)):
        raise ValueError("Duplicate repository name")
    grants = set()
    for resource in resources.values():
        if resource["type"] != COLLABORATOR:
            continue
        props = resource["properties"]
        target = props.get("repository")
        match = re.fullmatch(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\.name\}", target or "")
        if match:
            if match[1] not in repositories:
                raise ValueError("Dangling repository reference")
            target = repositories[match[1]]
        else:
            target = repo_name(scalar(target))
        # A literal target can enroll access to an existing repository without
        # adopting its settings. Resource references must resolve above.
        if not bot or scalar(props.get("username")) != bot or scalar(props.get("permission")) != "push":
            raise ValueError("Only configured bot push grants supported")
        full = owner + "/" + target
        if full.lower() in {g.lower() for g in grants}:
            raise ValueError("Duplicate grant")
        grants.add(full)
    return Deployment(owner, control, branch, environment, bot, int(bot_id) if bot_id else None,
                      repositories, frozenset(grants))


def current():
    return parse(load(ROOT / "Pulumi.yaml"))


def codeowners(config):
    return ("# Generated from deploymentOwner in Pulumi.yaml; do not edit directly.\n"
            "# Regenerate: .venv/bin/python scripts/deployment.py --render-codeowners\n"
            f"* @{config.owner}\n")


def check_codeowners(config):
    if (ROOT / ".github/CODEOWNERS").read_text() != codeowners(config):
        raise ValueError("CODEOWNERS differs from Pulumi.yaml; run deployment.py --render-codeowners")


def main(args=()):
    # Secretless workflow phase: only validated public values reach GITHUB_OUTPUT.
    import os
    import preflight
    config = current()
    if list(args) == ["--render-codeowners"]:
        (ROOT / ".github/CODEOWNERS").write_text(codeowners(config))
        return
    if args:
        raise ValueError("Unsupported configuration command")
    preflight.check_identity(os.environ, require_token=False)
    outputs = dict(owner=config.owner, repository=config.full_repository,
                   branch=config.apply_branch, environment=config.environment,
                   command="up" if os.environ["GITHUB_REF"] == config.apply_ref else "preview",
                   has_grants=str(bool(config.grants)).lower())
    with open(os.environ["GITHUB_OUTPUT"], "a") as stream:
        for key, value in outputs.items():
            stream.write(f"{key}={value}\n")


if __name__ == "__main__":
    import sys
    main(sys.argv[1:])
