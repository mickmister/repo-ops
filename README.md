# repo-ops — personal GitHub control plane

Native Pulumi YAML for **mickmister's personal repositories**, using the official
[`pulumi/github`](https://github.com/pulumi/pulumi-github) provider and
[`pulumi/actions`](https://github.com/pulumi/actions). No inventory generator,
Sigstore integration, Pulumi Cloud, or Git-backed state.

## What runs today

`Pulumi.yaml` registers a GitHub provider scoped to `mickmister`, pinned to
**6.6.0**, three unchanged singular collaborator grants (`mickmister-agent` with
`push` on `gh-agentic-workflows`, `github-ultimate`, and `workspace-nuggets`), and
four protected native Repository resources: those three repositories plus `repo-ops`.
The baseline import apply succeeded in [run 49497640599](https://github.com/mickmister/repo-ops/actions/runs/49497640599),
with four imported resources and five unchanged resources. This update removes the import
options and declares auto-merge and squash-only merging on all four repositories.
Only `name` and four merge flags are owned; the other 29 pinned Repository inputs
are explicitly ignored. No protection-policy or invitation acceptance resources
are declared. Unrelated collaborators and repository settings are preserved.

The requested final policy on **all repositories managed by this repo**, not all
repositories owned by the GitHub account, is auto-merge enabled and squash only:
`allowAutoMerge`/`allowSquashMerge: true`, `allowMergeCommit`/`allowRebaseMerge: false`.
This final PR update sets those flags, retains logical IDs and the ignore lists,
and restores main-only applies. The branch update previews the policy before the approved main apply. See the
[baseline table and staged procedure](RUNBOOK.md#repository-adoption-stage).
Final-policy enforcement still requires the approved main apply. This enables GitHub's
repository auto-merge capability, not automatic opt-in for every PR; existing
`gh pr merge --auto --squash` use is separate. Required reviews/checks still apply;
no bypass or protection changes are included.
A preview sends no invitations. A successful owner-approved apply is followed in
that same job by a separate idempotent invitee acceptance pass (not a Pulumi resource).
It accepts only the three explicit grants above, from `mickmister` to
`mickmister-agent`, with API permission `write` (Pulumi `push`).
Every branch push requests approval through the `repo-ops-admin` environment.
Exact `refs/heads/main` runs `pulumi up --refresh`, then invitation acceptance
only after successful apply. Every other valid branch, including `repo-ops-r2-agent`, runs `pulumi preview --refresh`
and posts a redacted PR comment when a matching PR exists. Input-free manual dispatch
uses the same branch routing. Tags and deleted pushes cannot run.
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
The reporter posts a new comment for each preview update and keeps earlier comments. It rejects older runs when a newer preview comment exists.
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

## Create a repository

The same workflow can create new repositories from declarations in the root
`Pulumi.yaml`. No workflow inputs or separate creation job are needed.

1. Copy the entry from [examples/new-repository.yaml](examples/new-repository.yaml)
   under `resources` in the root `Pulumi.yaml`.
2. Set a unique logical ID, which identifies the resource in Pulumi, and a new GitHub
   repository name. Set `visibility` to `private` or `public` and add a description if needed.
3. Submit a PR and approve the branch preview. For one new repository, expect one
   resource to create and the existing resources to remain unchanged.
4. Merge the PR and approve the main apply. Pulumi creates the repository under `mickmister`.

The example enables auto-merge and squash merging, disables merge commits and rebase
merging, and protects the resource against deletion. It initializes the repository
with a README. GitHub chooses the initial default branch from the owner's configuration.

Omit `options.import` for a new repository. Use the adoption procedure for an existing
repository. The 29 ignored fields on the original four repositories preserve their
existing settings. New repositories use explicit creation settings without that ignore list.

Creating a repository does not grant bot access. To add the bot, declare a protected
`RepositoryCollaborator` with `repository: ${yourRepository.name}`, username
`mickmister-agent`, and permission `push`. Add its full repository name to
`ALLOWLIST` in `scripts/accept_invitations.py` in the same PR so the main job can accept
the invitation. Auto-merge capability does not opt each PR into automatic merging.

## Layout and checks

- `Pulumi.yaml`: pinned owner provider, four narrow repository merge policies, and three unchanged protected collaborator grants.
- `examples/new-repository.yaml`: creation entry to copy into the root resources map; the workflow does not deploy the example file itself.
- `.github/workflows/validate.yml`: secretless PR checks, no preview or provider calls.
- `.github/workflows/apply.yml`: owner-approved main apply plus isolated acceptance; non-main preview plus redacted PR reporting.
- `scripts/accept_invitations.py`: stdlib-only bounded allowlist acceptance, bot identity and current-head checks.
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
no `up` ran in those historical previews. The parent verified successful Apply
[49454416483](https://github.com/mickmister/repo-ops/actions/runs/49454416483)
at `f281e9e`, including successful step states; no detailed provider-log evidence
is asserted here. Parent subsequently verified **SUCCESS** in
[run 49465396296](https://github.com/mickmister/repo-ops/actions/runs/49465396296)
at `190d2ee`: provider logs showed `Resources: 5 unchanged`, and acceptance
reported `matched=3 accepted=3`. Parent bot API checks now show `push=true` and
`admin=false` on all three repositories. This is prior-run evidence; no new hosted
apply or acceptance has been run for this cleanup.
Preview can read GitHub resources but must not write them. Backend metadata and lock activity are not GitHub resource changes.
All Pulumi runs share one non-canceling concurrency group. GitHub can replace
pending runs, so not every pushed commit necessarily executes. Preflight rejects
a run whose exact triggering branch no longer points to its immutable SHA.
Repository adoption succeeded. Final merge-policy enforcement requires the approved main apply of this update. Other production resource policies remain separate.
Acceptance uses only the protected classic `AGENT_GITHUB_PAT` (`repo:invite`),
verified as `mickmister-agent`; the builtin token reads the exact branch head.
It receives no owner PAT, backend credentials, or passphrase. Acceptance failure
fails its step/run but never undoes successful apply; failed apply/preflight skips
acceptance. Non-main previews never run acceptance or receive the bot PAT.
For retry, rerun the central main job and approve it again after source review:
a no-op apply can precede an idempotent no-pending-invitations pass.
See the runbook for retry limits.
Use native squash auto-merge after required reviews and checks. No workflow merges PRs.
