# Repository operations

Native Pulumi YAML, the official pinned GitHub provider (`6.6.0`), and approval-gated
GitHub Actions. **`Pulumi.yaml` is the only deployment/account/inventory source.**
There is no private resource DSL, per-repository Python allowlist, or fixed inventory
contract. Repository settings are authoritative in YAML. A small native YAML compiler
hook derives Repository `ignoreChanges` from the checksum-pinned provider schema:
**only explicitly declared input properties are managed; all remaining inputs are
ignored**. Add a property (for example `description` or `visibility`) to deliberately
start managing it. Do not declare Repository `ignoreChanges` yourself; the compiler
rejects it rather than overriding conflicting intent. Other resource types are unchanged.

## Fork once

1. Edit the scalar `variables` in root `Pulumi.yaml`:
   - `deploymentOwner`: your personal GitHub account (not an organization).
   - `controlRepository`: the short name of this automation repository.
   - `applyBranch`: the branch allowed to apply; every other valid branch previews.
   - `approvalEnvironment`: your protected GitHub Actions environment name.
   - `agentLogin` and quoted `agentId`: optional bot account login and numeric GitHub
     user ID. Omit both when there are no bot grants.
2. Replace the resources with your own intended inventory. Keep explicit provider
   references and deletion protection. Do not copy upstream state or try to import
   upstream accounts. Existing logical IDs must stay stable when modifying an
   existing deployment. See [RUNBOOK.md](RUNBOOK.md) for adoption versus creation.
3. Create the configured environment and required reviewer(s), with administrator
   bypass disabled. Decide self-review policy explicitly; a solo operator may need
   self-review allowed. Configure required code-owner reviews and branch protection
   in GitHub. The program does not provision those protection rules.
4. Set up the private DIY backend, credentials and environment secrets described
   in the runbook. Manually initialize an empty stack once, then preview and approve.

Forks that retain upstream identity fail the secretless configuration guard before
any privileged job can select an environment. A fork must deliberately configure
its own identity, reviewers, credentials and backend.

GitHub requires literal usernames in `CODEOWNERS`. That file is a generated artifact,
not a second configuration source. After installing the parser dependencies below,
run this command whenever `deploymentOwner` changes and commit the generated file
alongside `Pulumi.yaml`:

```sh
.venv/bin/python scripts/deployment.py --render-codeowners
```

Validation rejects a `CODEOWNERS` file that differs from the YAML-derived declaration.
Routine repository or grant additions do not change this artifact.

## Routine enrollment: YAML only

Add a native Repository resource under root `resources`; copy
[`examples/new-repository.yaml`](examples/new-repository.yaml) as a starting point.
Choose a unique logical ID and actual name, **explicit initial visibility and
initialization** (`autoInit`), and desired merge settings. New repositories must
omit `import` and any explicit `ignoreChanges` list. Keep
`provider: ${github}` and `protect: true`.

Optionally add a singular bot grant in the same file:

```yaml
  projectAgent:
    type: github:index/repositoryCollaborator:RepositoryCollaborator
    properties:
      repository: ${projectRepository.name}
      username: ${agentLogin}
      permission: push
    options:
      provider: ${github}
      protect: true
```

No Python, workflow, test or documentation edit is required for enrollment or
removal. The acceptance allowlist is derived from current declared grants, not all
repositories. Removing a grant immediately removes invitation eligibility; actual
protected-resource deletion still needs deliberate Pulumi lifecycle handling.
For access to an existing repository without adopting its settings, use its short
literal name as the collaborator's `repository` value. No Repository declaration is
needed for access-only enrollment. For a repository created in the same apply, use
`${projectRepository.name}` so Pulumi creates the repository before granting access.
An existing collaborator grant can be adopted with its literal `options.import`
ID (`repository-name:bot-login`). Remove that option after successful adoption.
Open a PR, inspect the branch preview, merge into the configured apply branch,
and approve the apply. This does not automatically enable auto-merge on every PR
or create protection rules. No remote creation is claimed by the local tests.

## Runtime boundaries

A secretless job checks out the immutable event SHA, installs checksum-pinned
PyYAML in a venv, validates public deployment/event identity and exports only
validated public routing values. Privileged jobs use the configured environment,
immutable checkout, the same parser and post-approval exact-current-head checks.
All branch pushes and input-free dispatches are supported; deleted pushes, tags,
and pull-request events cannot deploy. Apply and manual bootstrap share
noncanceling concurrency. Normal operations use refresh/diff, no stack upsert,
suppressed outputs and no raw artifacts or logs.

The owner PAT is used only for Pulumi. The builtin token reads branch heads and
posts **preview-only**, redacted comments to a fresh same-repository PR. The bot
PAT is isolated to invitation acceptance after a successful apply on the configured
apply branch. Acceptance supports **one configured bot**, exact owner/inviter/login,
numeric authenticated bot ID, `write` invitations for declared `push` grants,
optional expiry checks and bounded complete pagination before any PATCH. No
grants means no bot credentials or invitation API calls are needed.

The shared strict loader resolves only scalar `${variable}` metadata and exact
`${repositoryLogicalId.name}` grant targets. It rejects aliases, duplicate keys,
malformed identities/refs, inconsistent providers and unsupported grants. It is
not a general expression interpreter: other property expressions remain native YAML.
The separate native compiler only inserts options into the original source text,
without evaluating or reserializing scalars/functions, then reparses and checks that
only the intended options changed. Block mapping tags and unused anchors retain
their original text; aliases remain unsupported. Typed validation uses the native
runtime's scalar rules: plain `on`, `off` and dates are strings, `true`/`false` are
booleans, and quoted booleans/numbers remain strings. Explicit scalar tags support
only `!!str`; all others (including otherwise valid `!!bool`, `!!int`, `!!float`,
`!!null` and `!!timestamp`) are deliberately refused before compiler output and
by typed validation. Use untagged native values or quoted strings instead. This
restriction does not affect block mapping `!!map` tags or unused anchors.
It rejects duplicate keys,
unknown Repository inputs and unsupported property-map shapes.

## Checks and qualifications

```sh
python3 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements-validation.txt
bash scripts/fetch-validation.sh
.venv/bin/python scripts/validate.py
.venv/bin/python -m unittest discover -s tests -v
.cache/actionlint -shellcheck= .github/workflows/*.yml
bash -n scripts/*.sh
git diff --check
```

Direct Pulumi invocations use the same `runtime.name: yaml` / `options.compiler`
hook as Actions; there is no generated `Main.yaml` to go stale. Install the venv
and fetch the schema first (`bash scripts/fetch-validation.sh --schema-only` avoids
actionlint). Missing/corrupt schema fails closed before provider operations.

`bash scripts/offline-engine-smoke.sh` proves CLI 3.153.1 package discovery uses
the real hook, then rejects a corrupt-schema fixture. It uses isolated HOME, empty
credentials, and a loopback-only network namespace; no backend/state/resource calls.
Its temporary `--system-site-packages --without-pip` venv uses locally available
Python/PyYAML solely for this offline proof, not for production dependency setup.

The requirements file targets CPython 3.12 / Ubuntu 24.04 x86_64. Schema validation
and synthetic API tests do not prove remote permissions, resource creation, lock
recovery, or a complete owner-protection policy. See [verification evidence and
limits](docs/verification.md). Never put backend locations, state or credentials
in documentation, public logs, artifacts or PR comments.
