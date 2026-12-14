# repo-ops — personal GitHub control plane

Native Pulumi YAML for **mickmister's personal repositories**, using the official
[`pulumi/github`](https://github.com/pulumi/pulumi-github) provider and
[`pulumi/actions`](https://github.com/pulumi/actions). No inventory generator,
Sigstore integration, Pulumi Cloud, or Git-backed state.

## What runs today

`Pulumi.yaml` registers only a GitHub provider scoped to `mickmister`, pinned to
**6.6.0**. It does **not** discover, import, create, change, or delete any repository.
Every branch push requests approval through the `repo-ops-admin` environment.
Non-main branches run `pulumi preview --refresh`. Exact `main` runs `pulumi up`
with refresh, without a separate preview approval. Manual dispatch follows the
same branch routing and has no mode input. Tags and deleted pushes cannot run.
All configurable inputs use protected environment secrets, not GitHub variables.
There is no enable switch. Missing inputs fail preflight after approval.

The owner must set `repo-ops-admin` → `Deployment branches and tags` to
`No restriction`. This permits every branch name, including arbitrary slash depths.
Keep `mickmister` as the required reviewer. Keep administrator bypass disabled.
This also removes environment-level tag filtering. This workflow excludes tags
through its branch-only push trigger and job/preflight ref guards, not environment policy.
Future workflows that use this environment need equivalent tag guards.
The owner reported that environment rules changed. No remote configuration changed here.
Keep these reviewer and no-bypass requirements.
See [RUNBOOK.md](RUNBOOK.md) for owner setup.
Before approval, review that branch's workflow, scripts, and Pulumi program.
Preview receives the same admin PAT as apply. It does not sandbox arbitrary branch
code. Public logs can expose nonsecret private inventory and provider metadata.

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
- `.github/workflows/apply.yml`: owner-approved branch preview or main apply, serialized across one stack.
- `.github/workflows/initialize-stack.yml`: temporary branch-push and manual, owner-approved empty stack initialization only.
- `scripts/bootstrap.py`: shared input/current-head guards, exact CLI version, login, and fixed stack initialization.
- `scripts/preflight.py`: post-approval identity, input, branch/command, and current-branch checks.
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

Provision storage and environment controls outside this project before approving a run.
Nothing here provisions its own R2 bucket, token, GitHub environment, or initial repository protection.
The separate `Initialize stack` workflow can initialize the configured empty stack.
It cannot run the Pulumi program or manage GitHub resources. It receives no owner or agent PAT.
It shares `repo-ops-admin` approval and the non-canceling concurrency group with preview/apply.
It temporarily runs on every branch push and retains manual dispatch with no inputs. PR events, tags, and deleted pushes cannot initialize.

A branch push creates the bootstrap run before merge. This temporary push mode does not require a default-`main` merge.
Manual `workflow_dispatch` remains optional after merge. GitHub requires the workflow definition on the default branch for manual dispatch.
Both preview/apply and initialization trigger on push and share one concurrency slot. Their order is not guaranteed.
If preview or main Apply holds the slot while awaiting approval, cancel that run only before Pulumi starts.
Withholding approval alone can block initialization. Then approve `Initialize stack` in `repo-ops-admin` after reviewing its exact branch source.
Do not cancel active writers or force unlock. Wait for active operations to finish.
Use the existing environment secrets. No enable flag is needed.
Avoid competing pushes during bootstrap. Pending runs can supersede each other. Rerun initialization if its pending run is replaced.
After the first successful live initialization, first restore initialization to manual-only through a reviewed follow-up commit.
Do not restore manual-only before success. This patch does not restore it automatically.
Then rerun branch preview and approve that new run separately.
If main Apply was canceled, start or rerun it separately after reviewing preview, then approve it.
Further pushes before the follow-up still attempt initialization. These attempts fail if the stack exists, by design.
If a stack already exists or its URL, prefix, or name is uncertain, inspect it privately first.
Do not create an unrelated stack to bypass a selection failure.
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
The approved preview failed at `selectStack` because it could not find the configured stack.
The owner reported that a stack existed. This does not establish its URL, prefix, or name.
No live bootstrap or successful preview is claimed by this change.
Preview still needs an initialized R2 stack and fresh owner approval. Preview can read GitHub resources but must not
write them. Backend metadata and lock activity are not GitHub resource changes.
All Pulumi runs share one non-canceling concurrency group. GitHub can replace
pending runs, so not every pushed commit necessarily executes. Preflight rejects
a run whose exact triggering branch no longer points to its immutable SHA.
Invitation acceptance, production adoption, and production resource policies remain pending. `AGENT_GITHUB_PAT` is only for invitation
acceptance and is not wired into any workflow. Use native squash auto-merge after
required reviews and checks. No workflow merges PRs.
