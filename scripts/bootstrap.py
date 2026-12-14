#!/usr/bin/env python3
"""Initialize only the configured DIY stack. Never print CLI output or inputs."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import preflight


def check_inputs(env):
    preflight.check_identity(env, dispatch_only=True)
    preflight.check_storage(env)
    if "PULUMI_COMMAND" in env:
        raise ValueError("No command override allowed")


def initialize(env, fetch, run=subprocess.run):
    stage = "preflight"
    try:
        preflight.check_head(env, fetch, check_inputs)
        # Do not forward GitHub tokens, inherited AWS profiles, debug controls,
        # or local Pulumi login/configuration to the CLI.
        with tempfile.TemporaryDirectory(prefix="pulumi-init-") as home:
            cli_env = {key: env[key] for key in (
                "PATH", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
                "AWS_REGION", "PULUMI_CONFIG_PASSPHRASE") if key in env}
            cli_env.update(HOME=home, PULUMI_HOME=home,
                           AWS_CONFIG_FILE=str(Path(home) / "aws-config"),
                           AWS_SHARED_CREDENTIALS_FILE=str(Path(home) / "aws-credentials"),
                           AWS_EC2_METADATA_DISABLED="true", PULUMI_SKIP_UPDATE_CHECK="true")

            def call(args):
                return run(["pulumi", *args], env=cli_env, capture_output=True,
                           timeout=120, check=False)

            stage = "version"
            result = call(["version"])
            if result.returncode or result.stdout.strip() != b"v3.153.1":
                raise ValueError("Version rejected")
            stage = "login"
            if call(["login", env["PULUMI_BACKEND_URL"], "--non-interactive"]).returncode:
                raise ValueError("Login rejected")
            stage = "init"
            if call(["stack", "init", "--stack", env["PULUMI_STACK"],
                     "--secrets-provider", "passphrase", "--non-interactive"]).returncode:
                raise ValueError("Init rejected")
    except Exception:
        print(f"Stack initialization stopped at {stage}. No further operation ran.", file=sys.stderr)
        if stage == "init":
            print("The stack can already exist. Inspect the configured backend and stack privately before retrying.", file=sys.stderr)
        return 1
    print("Empty stack initialized. No Pulumi program or GitHub resource operation ran.")
    return 0


def main():
    return initialize(os.environ, lambda url: preflight.fetch_head(os.environ, url))


if __name__ == "__main__":
    sys.exit(main())
