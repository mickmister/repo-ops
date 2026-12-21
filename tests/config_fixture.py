"""Synthetic deployment through the production YAML loader, never live identity."""
from pathlib import Path
from unittest.mock import patch
import deployment


def document():
    doc = deployment.load(Path(__file__).resolve().parents[1] / "Pulumi.yaml")
    doc["variables"].update(deploymentOwner="fork-owner", controlRepository="control-plane",
                            applyBranch="main", approvalEnvironment="test-approval",
                            agentLogin="sample-agent", agentId="123456")
    # Replace inventory too: runtime regressions do not mirror deployment names.
    doc["resources"] = {
        "github": doc["resources"]["github"],
        "alpha": {"type": deployment.REPOSITORY, "properties": {"name": "sample-a"},
                  "options": {"provider": "${github}", "protect": "true"}},
        "beta": {"type": deployment.REPOSITORY, "properties": {"name": "sample-b"},
                 "options": {"provider": "${github}", "protect": "true"}},
        "alphaGrant": {"type": deployment.COLLABORATOR,
                       "properties": {"repository": "${alpha.name}", "username": "${agentLogin}", "permission": "push"},
                       "options": {"provider": "${github}", "protect": "true"}},
        "betaGrant": {"type": deployment.COLLABORATOR,
                      "properties": {"repository": "sample-b", "username": "${agentLogin}", "permission": "push"},
                      "options": {"provider": "${github}", "protect": "true"}},
    }
    return doc


def install(test):
    config = deployment.parse(document())
    test.addCleanup(patch.stopall)
    patch.object(deployment, "current", return_value=config).start()
    return config

CONFIG = deployment.parse(document())
API = CONFIG.api
BOT = CONFIG.bot
BOT_ID = CONFIG.bot_id
