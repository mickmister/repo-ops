# repo-ops — personal GitHub control plane

Native Pulumi YAML for **mickmister's personal repositories**, using the official
[`pulumi/github`](https://github.com/pulumi/pulumi-github) provider and
[`pulumi/actions`](https://github.com/pulumi/actions). No inventory generator,
Sigstore integration, Pulumi Cloud, or Git-backed state.

## What runs today

`Pulumi.yaml` registers a GitHub provider scoped to `mickmister`, pinned to
**6.6.0**, and exactly three singular collaborator grants: `mickmister-agent` with
`push` on the existing `gh-agentic-workflows`, `github-ultimate`, and
`workspace-nuggets` repositories. Each grant uses that explicit provider and
`protect: true`. These are new owner-requested grants, not full repository adoption.
No repository creation, rename, settings, default-branch, or policy changes are
expected from this config; no repository, import, protection-policy, or invitation
acceptance resources are declared. Unrelated collaborators are preserved.
A preview sends no invitations. An owner-approved apply sends invitations;
acceptance by the invitee remains separate and is not wired.
Every branch push requests approval through the `repo-ops-admin` environment.
Ordinary non-main branches run `pulumi preview --refresh`. Exact `main` runs
`pulumi up --refresh`, without a separate preview approval.

**Narrow next-push exception:** a non-forced `push` on exact
`refs/heads/repo-ops-r2-agent` with event `before` equal to
`528208a935edc8075640dd76ec94572fc8e289a2` runs `up --refresh` after fresh owner
approval. This binds the next commit to the parent-verified reviewed preview;
it does not authorize all pushes on that branch. A following push has a different
`before` and automatically returns to preview, with no source revert needed.
Rerunning the original selected event can still apply while its exact triggering
SHA remains the current branch head; this is an event-bound exception, not a
consumable once-only token. Do not rerun the old preview as apply.
Manual dispatch on non-main remains preview (including this branch); main
dispatch remains up. There is no dispatch mode input. Tags and deleted pushes
cannot run. Apply never posts a preview comment.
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

After an attempted branch preview, the workflow finds the branch's open PR in this repository.
It assumes at most one open PR per branch. It requires the exact previewed commit before it posts a comment.
With no matching PR, preview runs without a comment. Opening a PR alone does not trigger preview.
A later push or rerun can add the comment.

The comment includes the result, actual diff, resource counts when available, commit SHA, and run link.
The reporter updates its identified `github-actions[bot]` comment and rejects older runs that try to overwrite newer results.
It explicitly redacts known credentials and private backend values before the API call,
removing the union of overlapping original matches, including crossing and chained spans.
It suppresses stack outputs and escapes preview text, then checks the final body again for known secrets.
Only the exact leading generated public marker/result/SHA/run-link header is exempt from private backend,
stack, and account metadata checks; credentials are checked across the entire body, including that header.
Repeated header text in the diff is never exempt. Reporter failures log only fixed stage labels, not raw errors.
Long diffs are truncated with a notice; output exceeding the JSON input limit is reported as unavailable, not as a diff.
Output travels as JSON on stdin, not a potentially oversized environment variable.
This is a public diff of declared repository configuration. Review that exposure before approval.
See the runbook for supported redaction forms and failure behavior.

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

- `Pulumi.yaml`: pinned owner provider and three protected, explicit collaborator grants on existing repositories.
- `.github/workflows/validate.yml`: secretless PR checks, no preview or provider calls.
- `.github/workflows/apply.yml`: owner-approved branch preview or main/selected next-push apply, serialized across one stack.
- `.github/workflows/initialize-stack.yml`: manual, owner-approved empty stack initialization only.
- `scripts/bootstrap.py`: shared input/current-head guards, exact CLI version, login, and fixed stack initialization.
- `scripts/preflight.py`: post-approval identity, input, branch/command, and current-branch checks.
- `scripts/preview_comment.py`: explicit redaction, current-PR lookup, and workflow-bot comments.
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

The optional historical fixture smoke (`scripts/offline-engine-smoke.sh`) no longer
applies to the current root: it intentionally refuses anything other than the
original provider-only configuration. Do not loosen it or run it against these
grants. Its historical network-isolated result is not grant validation. Use the
static checks above and a fresh owner-approved current-commit preview instead.
See `docs/verification.md` for evidence and limits.

Provision storage and environment controls outside this project before approving a run.
Nothing here provisions its own R2 bucket, token, GitHub environment, or initial repository protection.
The separate `Initialize stack` workflow can initialize the configured empty stack.
It cannot run the Pulumi program or manage GitHub resources. It receives no owner or agent PAT.
It shares `repo-ops-admin` approval and the non-canceling concurrency group with preview/apply.
It accepts only manual dispatch, with no inputs. Pushes, PR events, and tags cannot initialize.

The approved [bootstrap run](https://github.com/mickmister/repo-ops/actions/runs/49416590088) initialized the empty R2 stack successfully.
The temporary push trigger is removed. GitHub requires the workflow definition on the default branch for future manual dispatch.
Preview/apply and manual initialization share one concurrency slot.
If preview or main Apply holds the slot while awaiting approval, cancel that run only before Pulumi starts.
Withholding approval alone can block initialization. Then approve `Initialize stack` in `repo-ops-admin` after reviewing its exact branch source.
Do not cancel active writers or force unlock. Wait for active operations to finish.
Use the existing environment secrets. No enable flag is needed.
Avoid competing pushes during bootstrap. Pending runs can supersede each other.
The stack now exists. Run the branch preview and approve that run separately.
If main Apply was canceled, start or rerun it separately after reviewing preview, then approve it.
Do not initialize the existing stack again. Initialization fails if the stack exists, by design.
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
No credentials or private state are stored here. Live bootstrap evidence is recorded in `docs/verification.md`.

Private repositories remain in scope
when their declared names/settings and public log exposure are knowingly approved;
a separate private inventory is an option for confidential metadata.
Read the runbook in full before supplying any credential.
The earlier preview failed at `selectStack`. The subsequent approved bootstrap initialized the configured stack.
The approved [provider-only preview](https://github.com/mickmister/repo-ops/actions/runs/49421916247) succeeded with exactly two proposed stack/provider creations.
It proposed no GitHub repository changes. The parent also verified successful
[reporter run 49447173213](https://github.com/mickmister/repo-ops/actions/runs/49447173213)
at `5f1ff66` and its actual [PR comment](https://github.com/mickmister/repo-ops/pull/3#issuecomment-7721580772).
That historical **+2 means stack and provider state records, not two repositories**;
no `up` ran in that historical run. Parent subsequently verified approved
[grant preview 49451392744](https://github.com/mickmister/repo-ops/actions/runs/49451392744)
at `528208a935edc8075640dd76ec94572fc8e289a2` and the updated actual bot comment
linked above: **+5 to create: stack + provider + three collaborator grants**,
with no repository/settings/default-branch changes. No apply has run. The selected
next push requires fresh owner approval and is expected to apply these grants;
this is not a claim of hosted apply success. Review any unexpected diff and stop.
Future previews also need fresh owner approval.
Preview can read GitHub resources but must not write them. Backend metadata and lock activity are not GitHub resource changes.
All Pulumi runs share one non-canceling concurrency group. GitHub can replace
pending runs, so not every pushed commit necessarily executes. Preflight rejects
a run whose exact triggering branch no longer points to its immutable SHA.
The three grants await the separately owner-approved selected next-push apply
(or a later reviewed main apply).
Full repository adoption and production resource policies remain separately planned.
Invitation acceptance is still separate; `AGENT_GITHUB_PAT` remains untouched, is
only for invitation acceptance, and is not wired into any workflow. Use native squash auto-merge after
required reviews and checks. No workflow merges PRs.
