# repo-ops — personal GitHub control plane

Native Pulumi YAML for **mickmister's personal repositories**, using the official
[`pulumi/github`](https://github.com/pulumi/pulumi-github) provider and
[`pulumi/actions`](https://github.com/pulumi/actions). No inventory generator,
Sigstore integration, Pulumi Cloud, or Git-backed state.

## What runs today

`Pulumi.yaml` registers only a GitHub provider scoped to `mickmister`, pinned to
**6.6.0**. It does **not** discover, import, create, change, or delete any repository.
The workflow is OFF unless the repository variable `REPO_OPS_ENABLED` is exactly
`true`. Even the provider-only first run requires owner environment approval.

`examples/disposable/Pulumi.yaml` is a separate, opt-in project demonstrating a
real public repository, initialized/renamed default branch `main`, owner CODEOWNERS,
a single explicit collaborator with `push`, and main protection requiring one
owner CODEOWNERS approval with stale-review dismissal, without organization-only
review-dismissal restrictions. Personal accounts cannot enforce owner-exclusive
review dismissal. It is **never invoked by CI**.
All remote resources have `protect: true`; repository destruction would archive
rather than delete if protection were deliberately removed. Do not run this example
against an existing name. It sends a real collaborator invitation.

Broad PAT capability is not state adoption: only resources explicitly declared
and adopted into a stack are managed. New repositories can be added by reviewed
YAML changes, but are not automatically enrolled. Singular collaborator resources
are non-authoritative: unmanaged or pre-existing grants are **not** revoked.
Regular agents get only specifically approved grants, never this PAT or backend
credentials. Personal repository collaborators have write access (`push`), not
organization-style `triage`, `maintain`, or independent administrator roles.

## Layout and checks

- `Pulumi.yaml`: inert production foundation.
- `.github/workflows/validate.yml`: secretless PR checks, no preview or provider calls.
- `.github/workflows/apply.yml`: main-only, environment-approved, serialized apply.
- `scripts/preflight.py`: post-approval fail-closed identity/input/current-main checks.
- `scripts/validate.py`, `tests/`: bounded schema/security checks and negative cases.
- [RUNBOOK.md](RUNBOOK.md): exact bootstrap, adoption, recovery, and storage decisions.
- [docs/verification.md](docs/verification.md): pinned sources, semantics, evidence limits.

On Ubuntu 24.04 / Python 3.12 x86_64:

```sh
python3 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements-validation.txt
bash scripts/fetch-validation.sh
.venv/bin/python scripts/validate.py
.venv/bin/python -m unittest discover -s tests -v
.cache/actionlint -shellcheck= .github/workflows/*.yml
```

Downloads are bounded, public, and checksum verified. Validation uses no PAT or S3
credentials. The PyYAML hash intentionally supports only the CI wheel/platform;
other platforms can use their installed PyYAML for local checks. `actionlint`
1.7.7 is a validation tool, not a workflow action. Shellcheck is disabled because
it is not required/installed; Python tests cover the runtime guard.

Optional Linux-only native root smoke check: `bash scripts/offline-engine-smoke.sh`.
It downloads about 99 MB of pinned tools, then previews a temporary local backend
inside a network namespace with fake credentials. It never runs `up` or contacts
GitHub/S3. It deliberately supports only the initial provider-only fixture and is
not part of adoption validation. See `docs/verification.md` for evidence and limits.

**Bootstrap outside this project before enabling.** Nothing here provisions its
own S3 bucket, token, GitHub environment, or initial repository protection.
AWS S3 is only the implemented provisional baseline, not a user-selected provider;
no account/provider/bucket has been selected. Private repositories remain in scope
when their declared names/settings and public log exposure are knowingly approved;
a separate private inventory is an option for confidential metadata.
Read the runbook in full before supplying any credential.
