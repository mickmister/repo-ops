# repo-ops — personal GitHub control plane

Native Pulumi YAML for **mickmister's personal repositories**, using the official
[`pulumi/github`](https://github.com/pulumi/pulumi-github) provider and
[`pulumi/actions`](https://github.com/pulumi/actions). No inventory generator,
Sigstore integration, Pulumi Cloud, or Git-backed state.

## What runs today

`Pulumi.yaml` registers only a GitHub provider scoped to `mickmister`, pinned to
**6.6.0**. It does **not** discover, import, create, change, or delete any repository.
Preflight and apply stay OFF unless the `repo-ops-admin` environment secret
`REPO_OPS_ENABLED` is exactly `true`. GitHub requires environment approval before
this secret gate can run, even when the secret is missing or `false`.
The gate emits only a fixed `true` or `false` result, never the secret value.
All configurable inputs use protected environment secrets, not GitHub variables.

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
own R2 bucket, token, GitHub environment, or initial repository protection.
**Cloudflare R2 is the selected state backend**, using its S3 API with region `auto`,
a separately checked `R2_ACCOUNT_ID`, and one canonical `PULUMI_BACKEND_URL`:

```text
s3://repo-ops/private/repo-ops?region=auto&endpoint=https%3A%2F%2F0123456789abcdef0123456789abcdef.r2.cloudflarestorage.com&s3ForcePathStyle=true
```

The account is synthetic. The bucket is likely `repo-ops`, but it is not confirmed.
The private prefix `private/repo-ops` is illustrative. Confirm both before use.
An HTTPS endpoint URL alone, including one ending in `/repo-ops`, is not a valid
Pulumi backend URL. Use the `s3://bucket/private-prefix` form above.
Only the global endpoint is supported. Other jurisdictions need a reviewed change. Retained
`STATE_ACCESS_KEY_ID` / `STATE_SECRET_ACCESS_KEY` environment secrets map to runtime
`AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`: **bucket-scoped R2 Object Read & Write
S3 keys**, not a Cloudflare bearer token. Use a dedicated private bucket, public
r2.dev/custom domains OFF, separate from all reporting/artifacts. R2 has no S3 bucket
versioning; same-bucket Pulumi history is not independent backup. The runbook covers
owner-operated private off-bucket exports, recovery and live verification gates.
No real R2 account, bucket, credentials or remote tests are supplied here.

Private repositories remain in scope
when their declared names/settings and public log exposure are knowingly approved;
a separate private inventory is an option for confidential metadata.
Read the runbook in full before supplying any credential.
Authenticated preview, invitation acceptance, production adoption, and production
resource policies remain pending. `AGENT_GITHUB_PAT` is only for invitation
acceptance and is not wired into any workflow. Use native squash auto-merge after
required reviews and checks. No workflow merges PRs.
