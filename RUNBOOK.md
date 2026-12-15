# Operator runbook

Every branch push and input-free manual dispatch uses the same owner-approved
routing: exact `refs/heads/main` applies then accepts invitations after success;
all other valid branches preview and report a redacted diff to the matching PR.

## Current scope: repository merge policy and three unchanged grants

The root keeps the pinned `mickmister` provider (`6.6.0`) and three singular
`RepositoryCollaborator` resources granting `mickmister-agent` personal-account
`push` on `gh-agentic-workflows`, `github-ultimate`, and `workspace-nuggets`.
Their logical IDs, grant strings, and acceptance allowlist are unchanged.
Four native Repository resources manage those repositories plus `repo-ops` itself.
The baseline imports succeeded in run `49497640599` at `0bd60fb`:
four imported resources and five unchanged resources. This update removes the import
options, declares the final merge policy, and restores main-only applies.
All resources use `${github}` explicitly and `protect: true`. Unrelated grants
remain unmanaged and are not revoked. No branch/protection-policy resources or
invitation accepters are included.

### Repository adoption stage

The completed adoption stage imported existing settings without changing them.
A read-only GitHub check after the apply confirmed this baseline. These are adoption
values, not the desired merge policy in the current declarations:

| Repository | allowAutoMerge | allowSquashMerge | allowMergeCommit | allowRebaseMerge | Default branch (unmanaged) |
| --- | --- | --- | --- | --- | --- |
| repo-ops | true | true | false | false | main |
| gh-agentic-workflows | false | true | false | false | vk/46e5-vd-multi-instanc |
| github-ultimate | false | true | false | false | vk/46e5-vd-multi-instanc |
| workspace-nuggets | false | true | true | true | main |

All four were observed public/nonarchived. Do not declare visibility, description,
or default branch from these observations. The ownership boundary is `name` plus
the four merge flags; `ignoreChanges` explicitly covers every other input in the
pinned 34-input schema (29 ignored), repeated explicitly for each repository.
The Pulumi YAML runtime does not support aliases; the local loader rejects them too.
On import the pinned engine copies old ignored inputs before Check/Diff; on later
updates the existing `refresh: true` preserves refreshed unrelated values.

1. Review the completed baseline import evidence in run `49497640599`.
   It reports four imported resources and five unchanged resources.
2. Push this final PR update and approve its preview in `repo-ops-admin`.
   Expect three repository updates: enable auto-merge on the three grant targets,
   and disable merge commits and rebase merging on `workspace-nuggets`.
   Expect `repo-ops`, the provider, the stack, and all three grants to remain unchanged.
   Reject repository creation, replacement, deletion, imports, or unrelated setting changes.
3. After reviewing the preview, merge the PR and approve the main apply.
   Verify the final flags through GitHub before closing the policy goal.

CLI **3.153.1** requires matching declarative import inputs; it does not perform
import-and-update in one step. See the pinned source evidence in
[docs/verification.md](docs/verification.md#pinned-import-semantics).
The historical false auto-merge flags in the table enabled adoption, not the final policy.
Scope is **all repositories managed by this repo**, not all account-owned repos.
Future enrollment requires reviewed configuration additions; grant coverage tests
prevent adding a managed grant without a corresponding repository declaration.
Repository capability does not automatically opt every PR into auto-merge:
`gh pr merge --auto --squash` is separate. Existing reviews/checks remain required;
no policy bypass, protection, CODEOWNERS, or template changes are included.

### Create a new repository

Use the [README creation procedure](README.md#create-a-repository) and the
[creation example](examples/new-repository.yaml). Add the resource to the same root
`Pulumi.yaml`, with the same four merge flags and explicit provider and deletion protection.
The example file is a resource fragment, not a separate Pulumi project or a workflow input.

For a new repository, omit `import` and the legacy `ignoreChanges` list. Branch
commits preview creation. Only the approved main apply creates the repository.
Later applies update the same resource through its saved state. Keep its logical ID stable.
All new repository declarations must retain auto-merge and squash-only merging.
The tests allow additional repositories and check that every managed grant still
has a repository declaration. The original four repositories retain their narrow
ownership boundary. New repositories can declare creation settings such as visibility
and initialization without extending the original four repositories' ownership.

For optional bot access, declare the collaborator against `${yourRepository.name}`
and add `mickmister/new-repository-name` to the acceptance allowlist in the same PR.
The reference makes Pulumi create the repository before it creates the grant.

The historical successful +2 preview means stack/provider state records, not two
repositories. Parent verified reporter run
[49447173213](https://github.com/mickmister/repo-ops/actions/runs/49447173213) at
`5f1ff66` and its [actual comment](https://github.com/mickmister/repo-ops/pull/3#issuecomment-7721580772);
no `up` ran in that preview. Parent subsequently verified successful Apply
[49454416483](https://github.com/mickmister/repo-ops/actions/runs/49454416483)
at `f281e9e`, including step states; no detailed provider log is asserted here.
Parent subsequently verified **SUCCESS** in
[run 49465396296](https://github.com/mickmister/repo-ops/actions/runs/49465396296)
at `190d2ee`: provider logs showed `Resources: 5 unchanged`; acceptance reported
`matched=3 accepted=3`. Parent bot API checks now show `push=true`, `admin=false`
on all three. This is prior-run evidence, not a new cleanup run.
Stop and review unexpected changes. Parent handles publication and environment
approval. No new hosted apply or acceptance has been performed here.

Preview sends no invitations and never receives the bot PAT. Only successful
approved main apply is followed by separate invitee acceptance in the same job.
Acceptance is not a Pulumi resource. See the retry procedure below; this change
does not expand the three grants.
Broader adoption/policies and the creation/sandbox instructions below remain
separate scope, not actions required for these narrow repository imports.

Use the existing schema/policy validator, full tests, actionlint, and diff checks,
then the approved current preview. The optional historical provider-only fixture
smoke intentionally refuses this root. Do not loosen it or execute it against the
grants; its historical evidence does not validate current grants.

## 1. Bootstrap before approval (owner only)

Withhold preview/apply approval until bootstrap is complete.
Preview/apply and manual initialization share one concurrency slot.
If preview or main Apply holds the slot while awaiting approval, cancel that run only before Pulumi starts.
Withholding approval alone can block initialization. Then approve the reviewed initialization run.
Do not cancel active writers or force unlock. Wait for active operations to finish.
There is no enable switch. The separate `Initialize stack` workflow needs its own environment approval.
The parent/operator creates the public `mickmister/repo-ops` repository and remote.
This project does not create them.

1. Review all workflow/scripts before merging to `main`. Install `.github/CODEOWNERS`
   with `* @mickmister`. Outside this stack, protect exact branch `main`: require a
   PR, **one approving review**, **code-owner review**, **dismiss stale approvals**,
   require resolved conversations, forbid force pushes/deletions, and enforce on
   administrators (no routine bypass). Do not configure organization-only review
   dismissal restrictions on this personal repository.
   Require the status check **Validate / validate** after its first successful run.
   Confirm the actual emitted check name in GitHub before selecting it.
2. Create environment **repo-ops-admin** in Settings → Environments. Required
   reviewer: **mickmister**. **Prevent self-review: OFF** (the solo owner must be
   able to approve their own manual dispatch). Disable administrator bypass of
   environment protection where supported. The parent inspected required reviewer
   `mickmister`, `prevent_self_review: false`, and `can_admins_bypass: false`.
   The owner reported that environment rules changed after an earlier main-only restriction.
   Make sure that the current rules meet the requirements below.
   Set `Deployment branches and tags` to `No restriction`.
   Keep required reviewer `mickmister`, self-review prevention off, and administrator bypass off.
   The bot has Write access, not administrator access. The owner must make this UI change.
   No environment configuration changed here.

   `No restriction` permits every branch name, including names with arbitrary slash depths.
   It does not require branch patterns or proof of recursive pattern matching.
   It also removes environment-level tag filtering. This environment policy does not exclude tags.
   This workflow excludes tags through its branch-only push trigger and job/preflight ref guards.
   Future workflows that use `repo-ops-admin` need equivalent tag guards.
   Before approving operations, make sure that top-level and deeply nested branches can request approval.
   Make sure that this workflow rejects tag refs before credential use.
3. Environment approval is required for **every run**, including pushes, retries,
   manual dispatch, and branch previews. Never move the PAT to a
   repository secret available to ordinary workflows. Fork workflow-run approval
   is NOT environment approval. Never add `pull_request_target` or an admin PR
   preview event. Review the exact branch workflow, scripts, and Pulumi program
   before approval. Non-main previews receive the same admin PAT and backend keys
   as main applies. Preview is not a sandbox for arbitrary branch code.
   A malicious branch can use those credentials after approval.
4. Provision dedicated private R2 state storage externally as below.
   Configure the environment inputs below.
   Use the separate initialization procedure below only if the intended stack is absent.
   Create a dedicated expiring PAT for later preview/apply, not initialization.
   Make sure that an unapproved deployment cannot reach secrets.
5. After bootstrap and credential tests pass, push a non-main branch for authenticated preview.
   Approve that exact run in `repo-ops-admin` after reviewing its source.
   The initial provider-only preview already succeeded. For the current adoption,
   follow the matching-import checks above; the three existing grants should remain
   unchanged. Preview sends no invitations.
   The PR #3 branch import apply completed. Use the final policy preview procedure above.
   After review of the final policy preview, merge to `main` and approve its real apply separately.
   Do not approve stale queued deployments. Preflight requires the exact triggering branch's current SHA.

The job guard rejects wrong repositories, tags, unsupported events, and deleted
pushes before environment jobs. Checkout uses the immutable event SHA without
persisted credentials. Preflight requires `up` only on exact `refs/heads/main`
and `preview` on every other valid branch ref. Manual dispatch has no command
input and follows identical routing. Apply/preview requires preflight success.
Missing credentials fail closed after approval.
No credentials enter summaries or artifacts.

GitHub cannot self-approve a PR authored by the same user. The intended flow is an
agent-authored PR → owner approval → native squash auto-merge after required checks.
No workflow merges PRs. A sole owner's own PR needs an
independent eligible reviewer or a deliberate, audited emergency protection
change; environment self-approval does **not** waive PR review. For bootstrap and
break-glass recovery, temporarily adjust protection only as the owner, record why,
restore it immediately, and re-run validation. Do not add permanent agent bypass.

## 2. State backend and exact inputs

**Selected backend: Cloudflare R2, accessed through its S3-compatible API.**
The approved bootstrap and provider-only preview succeeded against R2. Lock contention and recovery remain untested.
Nothing here provisions storage. Confirm the actual account, bucket, and private prefix.
This implementation supports only the **default global jurisdiction endpoint**.
If EU/FedRAMP jurisdiction is required, stop: those endpoint variants are rejected
and need a separately reviewed compatibility/validation change before use.

Outside this stack, create a **dedicated private bucket**, not a shared prefix in
reporting/artifact storage. Keep **r2.dev public access and custom-domain public
access OFF**. Restrict account administrators. In Cloudflare R2's API token setup,
choose **Object Read & Write**, scoped to **only this bucket**; save the resulting
S3 **Access Key ID** and **Secret Access Key** securely. Do not use account Admin
credentials or a Cloudflare management bearer token as the secret key. This is
bucket-level scope, **not prefix-level scope**. Object listing, reading, writing
and deleting must all work, including `.pulumi` lock/history/checkpoint keys under
the prefix. Delete is essential for lock release. Do not configure retention rules
that prevent lock deletion (or lifecycle expiry that silently deletes state).
R2's S3 API does **not** support Get/PutBucketVersioning, AWS Object Lock, ACLs or
AWS IAM bucket policies. Do not follow AWS versioning/IAM/KMS/OIDC provisioning
recipes. See Cloudflare's official compatibility and token instructions:
https://developers.cloudflare.com/r2/api/s3/api/ and
https://developers.cloudflare.com/r2/api/tokens/ .

Set one canonical URL. Replace the synthetic account below.
The bucket is likely `repo-ops`, but it is not confirmed.
The private prefix `private/repo-ops` is illustrative. Confirm both before use.
An HTTPS endpoint alone, including a URL ending in `/repo-ops`, is invalid as a Pulumi backend.
Pulumi requires the bucket and private prefix in an `s3://` URL:

```text
s3://repo-ops/private/repo-ops?region=auto&endpoint=https%3A%2F%2F0123456789abcdef0123456789abcdef.r2.cloudflarestorage.com&s3ForcePathStyle=true
```

Set `R2_ACCOUNT_ID=0123456789abcdef0123456789abcdef` separately to the actual
32-character lowercase hexadecimal account ID. Preflight binds the endpoint to
that input; changing the URL alone cannot substitute another account. Use a
3–63-character lowercase alphanumeric/hyphen bucket name, starting/ending in an
alphanumeric character; prefix segments use only letters, digits, `_` and `-`.
No dots, empty segments, trailing slash, escapes or traversal in bucket/prefix.
All three query parameters are required, with no duplicates or extra parameters.
Endpoint value may be literal `https://...` or percent-encoded as shown (quote the
entire URL in a shell); no double encoding. SDK v1 is the pinned driver's default;
no `awssdk` parameter is needed or allowed. `s3ForcePathStyle=true` is the supported
v1 option, not the newer `usePathStyle` spelling. See source evidence in
[docs/verification.md](docs/verification.md). The URL is used unchanged by both
preflight and the Pulumi action; no second endpoint builder exists.

Git is for reviewed desired state, **not Pulumi state**. Checkpoints include IDs,
private inventory and sensitive metadata even when secret values are encrypted.
Pulumi DIY locking/history/backups are stored in this same bucket: they are **not
an independent backup**, nor proof of tested R2 locking/recovery. Maintain private
off-bucket exports as described in section 5. Never commit state, private stack
configs, saved plans, logs or inventories, or upload them as Actions artifacts.
Ignore rules are only a backstop. Pulumi Cloud tokens are not needed.

Store all configurable inputs in protected `repo-ops-admin` environment secrets, not GitHub variables.
Keep `AWS_REGION=auto` and owner `mickmister` as workflow constants.
Configure these names exactly:

| Location | Name | Value |
| --- | --- | --- |
| Environment secret | `PULUMI_BACKEND_URL` | exact R2 URL above with actual bucket/prefix/account |
| Environment secret | `PULUMI_STACK` | intended unqualified DIY stack, e.g. `prod`; must exist for preview/apply |
| Environment secret | `R2_ACCOUNT_ID` | actual 32-character lowercase hex account ID; global endpoint only |
| Workflow constant / local runtime | `AWS_REGION` | `auto`; not a GitHub variable, hardcoded in both workflow steps |
| Environment secret | `STATE_ACCESS_KEY_ID` | dedicated bucket-scoped R2 S3 Access Key ID |
| Environment secret | `STATE_SECRET_ACCESS_KEY` | corresponding secret |
| Environment secret | `PULUMI_CONFIG_PASSPHRASE` | nonempty high-entropy encryption passphrase; escrow offline |
| Environment secret | `REPO_OPS_PAT` | dedicated expiring owner admin fine-grained PAT |
| Environment secret | `AGENT_GITHUB_PAT` | invitation acceptance only, existing bot classic PAT with `repo:invite`; no new scopes |

Existing secret names are retained: `STATE_ACCESS_KEY_ID` maps to runtime
`AWS_ACCESS_KEY_ID`; `STATE_SECRET_ACCESS_KEY` maps to `AWS_SECRET_ACCESS_KEY`.
These are **R2 S3 API keys**, not AWS account keys or management bearer tokens.
No session token, AWS OIDC role, Cloudflare provider or management API is wired.
Rotate keys through the owner, test the replacement before revoking the old pair,
and keep these credentials only in `repo-ops-admin` (plus owner secure storage).

Install **Pulumi CLI 3.153.1** from its official release, verify its platform archive
against `pulumi-3.153.1-checksums.txt` obtained from that release, and install the
GitHub resource plugin `6.6.0`. Do not download/install an unpinned latest CLI.
On the owner's trusted workstation only, supply runtime variables through a secure
credential manager (no inline secret values in shell history, no shell tracing).
Use an isolated local AWS configuration (no inherited profile/session token or
custom endpoint overrides). Set `AWS_REGION=auto`. With `R2_ACCOUNT_ID`,
`PULUMI_BACKEND_URL`, `AWS_REGION`, `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY`, and `PULUMI_CONFIG_PASSPHRASE` already exported:

```sh
# Optional trusted-workstation alternative to the Initialize stack workflow.
pulumi login "$PULUMI_BACKEND_URL"
pulumi stack init prod --secrets-provider passphrase
pulumi stack select prod
# Keep generated Pulumi.prod.yaml private/ignored, including encryption metadata.
# Export GITHUB_TOKEN from secure storage only before owner-approved operations.
pulumi preview --stack prod --refresh
```

`stack init` writes initial backend metadata and empty state, and can create local stack configuration.
It does not run the Pulumi program or manage GitHub resources.
If the backend, passphrase, or stack is wrong, stop.
Normal preview/apply keeps `upsert: false`. It selects only and fails if the stack is absent.
It never creates a stack or defaults to Pulumi Cloud.
Preflight rejects missing or malformed inputs before a backend operation.

### Initialize the configured stack through CI

The earlier preview failed at `selectStack`: no configured stack was found.
The approved bootstrap run `49416590088` subsequently initialized the configured empty R2 stack.
Its temporary push trigger is now removed. The following procedure is for future deliberate initialization only.
If an existing stack is suspected, inspect those values privately before initialization.
Do not create an unrelated stack to hide a selection failure.

GitHub requires the workflow definition on the default branch for manual dispatch.
Manual initialization and preview/apply share one concurrency slot.

1. Make sure that the existing storage, stack, and passphrase secrets identify the intended stack.
2. In Actions, select `Initialize stack` and run it on a reviewed current branch.
3. If preview or main Apply holds the slot while awaiting approval, cancel that run only before Pulumi starts.
   Withholding approval alone can block initialization.
4. Wait for any active operation to finish. Do not cancel active writers or force unlock.
5. Review the exact branch workflow and scripts before approval.
6. Approve `Initialize stack` in `repo-ops-admin` as `mickmister`, with administrator bypass disabled.
7. If initialization fails, inspect the backend and stack privately before retrying.
8. After initialization succeeds, run branch preview and approve the new run separately.
9. After reviewing preview, start or rerun main Apply separately if it was canceled.
10. Approve that current main run separately.

Avoid competing pushes during bootstrap. Pending runs can supersede each other.
If a pending initialization run is replaced, rerun initialization when the slot is available.
Do not initialize an existing stack again. These attempts fail if the stack exists, by design.
This workflow accepts no inputs. It permits only manual branch dispatch and rejects pushes, PR events, and tags.
It uses the same non-canceling `repo-ops-admin-apply` concurrency group as normal operations.
It checks repository identity, branch syntax, and the current branch SHA after approval.
It installs CLI `3.153.1` through the pinned official action in install-only mode.
The script checks that exact version, logs in to the canonical backend, and runs fixed `stack init`.
It uses `--secrets-provider passphrase --non-interactive` and only the configured stack name.
If the stack exists, initialization fails. No selection fallback, reinitialization, or later mutation follows.
The script captures CLI output and reports only generic stage diagnostics.
It receives no `REPO_OPS_PAT` or `AGENT_GITHUB_PAT`.
No program, preview, refresh, import, update, export, plan, artifact, or state commit runs.
Do not commit the local stack configuration. There is no enable flag.
Live initialization and provider-only preview succeeded. Locking and recovery verification remain separate checks.

Remaining live storage gate (owner only, before approving CI): with actual
bucket-scoped keys on the trusted workstation, verify login and select/init of a
separate disposable stack, successful synthetic state writes and list/read/export,
then deletion/lock release. Verify the private endpoint/account and absence of
public r2.dev/custom-domain access. In a controlled disposable operation verify
that a second writer is blocked by the lock and normal completion releases it;
never test contention against production or force-unlock an active writer.
Rehearse off-bucket export/import/restore per section 5, retaining evidence
privately. No local validation here proves those remote behaviors. Bootstrap,
key setup and these live storage tests remain owner actions, not automatic CI tests.
The separate initialization workflow performs only the explicitly approved empty stack initialization.

### Preview comments

Keep the preview trigger on branch pushes. The workflow assumes at most one open PR for a branch.
It finds an open PR by owner and source branch, then checks the source repository and exact head SHA.
With no matching PR, preview completes without a comment. Opening a PR does not trigger preview.
Push a new commit or rerun a current push to request a comment after the PR exists.

The reporter uses the built-in `github.token`, named `GH_COMMENT_TOKEN`, with `contents: read` and `pull-requests: write`.
It does not use the owner PAT to authenticate comment requests.
The approved job receives the owner PAT as `REDACT_REPO_OPS_PAT` only to match and remove its value from text.
The reporter stays in the approved job because it needs the protected secret values for redaction.
Ordinary PR validation remains secretless.

Before publication, the reporter removes known token, R2 credential, passphrase, backend, account, and stack values.
It also removes the bucket, prefix segments, and endpoint from the backend URL.
Supported forms are literal values, JSON string escapes, percent encoding, form encoding, and standard or URL-safe base64.
Base64 forms include padded and unpadded values. Percent escapes include uppercase and lowercase hex digits.
HTML-escaped versions of these forms are also supported, including existing escaped text in stdout.
Each sanitization pass finds matches at every original start position and removes the union of overlapping spans
before replacement, including crossing, chained, and same-position nested matches. No sensitive prefix or suffix
of those matched spans is retained just because another match starts earlier.
After control cleanup, escaping, and truncation, credentials are checked across the whole final body and its
HTML-decoded form, including the generated header. Private backend/stack/account metadata checks exclude
only the exact leading header generated from the validated public marker, run/attempt, outcome, SHA, and run URL.
This permits a private bucket component equal to the public repository name without declassifying credentials.
The exact prefix must match; only its leading length is sliced. Repeated headers or public strings in the diff
are still payload and receive all metadata and credential checks. Notices, counts, replacement labels, and
truncation footer are also payload, checked both as formatted and HTML-decoded text.
Any remaining payload match or whole-body credential match withholds the diff rather than risking disclosure.
These are explicit replacements, not a guarantee for arbitrary encodings or private repository metadata.
Actions log masking alone does not protect API submissions. Review the public diff exposure before approval.

The comment contains the actual successful preview stdout, result, counts when available, SHA, and run link.
The action's `output` is stdout, not stderr or a structured resource-change summary.
It is passed as a JSON string through a single-quoted shell heredoc to Python stdin, never through argv/env.
JSON escapes literal newlines, so output cannot inject a delimiter line; the quoted heredoc disables shell expansion.
The generated runner script stays local; there is no raw-output artifact or separate saved diff.
The reporter reads at most 2 Mi JSON characters before parsing. Larger input receives a fixed unavailable-diff/counts notice,
not a partial or invented diff. GitHub runner expression/output limits can still fail the step before Python starts.
Pulumi runs with diff enabled, color disabled, and stack outputs suppressed.
The pinned action does not guarantee captured stdout after a failed preview.
In that case, the comment reports failure and unavailable details without rerunning preview.
The preview failure still fails the job. A reporting failure also fails the job.
If redaction fails, the reporter posts only a fixed safe notice and fails the job.
If the fallback payload matches private metadata or any part of the body (including its public header) matches
a credential, it posts nothing and fails. No credential is declassified even if it equals `repo-ops` or `Pulumi`.
Failures emit fixed stage labels: `input`, `identity`, `redaction`, `pr-lookup`, `comments`, `head`, or `publication`.
They never log raw exceptions, API bodies, URLs, or secret names/values. A withheld notice still fails the reporter.
It never uploads raw output, plans, state, or attachments.

The reporter bounds the comment below 60,000 UTF-8 bytes and labels truncated text.
It escapes HTML inside a preformatted block so that diff text cannot insert Markdown or close that block.
It posts a new comment for each preview update and keeps earlier comments.
It compares run IDs and attempts so that an older rerun cannot post after a newer result.
Immediately before publication, it rereads the branch and PR head. It rejects changed or closed PRs.
These reads are freshness checks, not a branch lock.
The reporter skips all apply runs, canceled runs, and a Pulumi step skipped after failed preflight.

### Invitation acceptance and central retry

Only after successful main apply, the same approved job runs `scripts/accept_invitations.py`.
A failed preflight/apply or any non-main preview skips acceptance and does not
expose the bot PAT at runtime. Acceptance failures fail the step/run without
rolling back successful apply. Read apply and acceptance stage results independently;
partial acceptance is possible if a later invitation fails.

For retry, rerun the central main job and approve it again in `repo-ops-admin`
after reviewing its current source. A no-op apply can precede an idempotent
no-pending-invitations pass. There is no separate acceptance workflow or manual
acceptance procedure. The combined job remains bounded to 30 minutes and shares
non-canceling concurrency with preview/initialization. Acceptance receives only
its step-scoped bot PAT and builtin read token, never owner/storage credentials
or the passphrase.

The acceptance script rechecks repository/event/ref identity and exact current branch head
using only the builtin read token, not storage/owner preflight. These are
point-in-time checks, not a branch lock. The bot token authenticates `GET /user`
(expected `mickmister-agent`, ID `369155458`) and invitation endpoints only.
The explicit allowlist is `mickmister/{gh-agentic-workflows,github-ultimate,workspace-nuggets}`.
Acceptance requires matching repository owner, inviter `mickmister`, invitee
`mickmister-agent`, API permission `write` (not Pulumi `push`),
and a positive numeric invitation ID. Null/malformed identities are never accepted.
The open-invitations endpoint can omit `expired`. Absence or false is eligible;
true or malformed expiry values are rejected.
Other invitations are untouched; no inventory is published or auto-enrolled.

Listing is bounded to 10 pages of 100, fetched completely before mutation;
a full final page fails closed. URLs are fixed to `api.github.com`, API version
`2022-11-28`; body hrefs/Link URLs are not followed and redirects are disabled.
Only PATCH 204 counts as accepted (no JSON decoding). Auth/list/PATCH failures
are real failures, not empty lists. A 404 disappearance race deliberately fails
closed, with no automatic retries or claim of acceptance. Rerun the central main
job after review and renewed approval; already-accepted invitations are absent
and become a no-op.
Safe logs contain fixed stages and counts, not tokens, response bodies or private
invitation inventory. No manual acceptance was performed during implementation.
Official endpoint/scope reference:
https://docs.github.com/en/rest/collaborators/invitations?apiVersion=2022-11-28

## 3. PAT and creation proof

Create a **dedicated fine-grained PAT as mickmister**, resource owner mickmister,
short explicit expiration (e.g. 30 days), named for repo-ops and rotated before
expiry. To manage **all personal repositories including newly created ones**, the
operator must deliberately select **All repositories**, not a selected-repository
list that excludes future repositories. This is broad capability; do not share it
with agents. Give repository **Administration: read/write** (creation, protection,
collaborators/settings) and **Contents: read/write** (CODEOWNERS/initial contents),
Metadata read implicit. Do not grant Actions/Workflows write unless separately
justified; this example does not write workflow files. No classic PAT `repo`
blanket scope is silently substituted.

Creation specifically uses **POST `/user/repos`**, not `/orgs/.../repos`. It needs
a user-authorized credential for this personal-account model; do not assume an App
installation token has the necessary user identity. GitHub's endpoint reference
lists fine-grained PAT support and **Administration (write)** (current docs also
list Repository creation write as an alternative). Reference:
https://docs.github.com/en/rest/repos/repos#create-a-repository-for-the-authenticated-user
The provider v6.6.0 schema confirms personal collaborator permission is `push`.
These docs are capability evidence, **not proof that a particular new PAT works**.

Before production adoption, the owner must approve a real sandbox run with the
actual PAT/storage, confirm authenticated identity is mickmister, create a uniquely
named public disposable repo, verify protection/CODEOWNERS/collaborator invitation,
confirm no broader grants, and record results privately. A denied creation call is
not a reason to fall back to GITHUB_TOKEN or an installation token. Correct PAT
permissions/selection or seek explicit owner authorization for a different design.
Rotate/revoke through the owner; never print PATs or API headers while debugging.

## 4. Disposable path and deliberate adoption

For the sandbox, use a **separate** DIY stack/project with the same secured backend
(or its own private prefix). On the trusted workstation, with explicit credentials
already exported and CLI pinned:

```sh
cd examples/disposable
pulumi login "$PULUMI_BACKEND_URL"
pulumi stack init sandbox --secrets-provider passphrase
pulumi config set repoName repo-ops-sandbox-UNIQUE --stack sandbox
pulumi config set agentUsername APPROVED-REAL-AGENT --stack sandbox
pulumi preview --stack sandbox --refresh
# Owner inspects the entire diff before this real privileged operation:
pulumi up --stack sandbox --refresh
```

No CI job automatically runs this. Local privileged commands are owner-only
bootstrap/recovery actions, not a bypass for regular agents. Default branch is
explicitly renamed to main before CODEOWNERS, regardless of account defaults.
Creation has a short unprotected initialization window; do not put sensitive code
in it. Collaborator invitation must be accepted before that identity can merge.
Check that GitHub's account/plan supports the requested rules; public personal
repositories support the baseline. Protection enforces code-owner approval,
stale dismissal and admin enforcement. With `* @mickmister` on the base branch,
code-owner review requires mickmister's approval of agent-authored changes to all
matched files, including CODEOWNERS itself. It does not grant an agent ownership,
permit self-approval of the owner's own PR, or make reviews impossible to dismiss.
Personal repositories do not support user/team dismissal restrictions: omit both
`restrictDismissals` and `dismissalRestrictions`. Users with the applicable GitHub
write/admin capability can dismiss reviews; this example cannot promise
owner-exclusive dismissal control. Required approval/code-owner review remains the
merge gate, but real dismissal and merge behavior must be verified in the personal
sandbox. Do not treat it as organization-style fine-grained review administration.
`protect: true` is Pulumi deletion/replacement protection, not branch protection
and not a ban on in-place property changes.

For existing repositories, **do not paste sandbox defaults**. Inventory actual
settings privately first. Use native YAML `options.import` with the exact remote ID
and matching existing properties, then owner-review preview before `up`:

```yaml
# Add under the root resources only after reviewing the real settings.
existingRepo:
  type: github:index/repository:Repository
  options:
    provider: ${github}
    protect: true
    import: ACTUAL-REPOSITORY-NAME
  properties:
    name: ACTUAL-REPOSITORY-NAME
    # Fill ALL relevant existing settings from a private read/import inspection.
    # This fragment is intentionally not a ready-to-apply adoption specification.
```

IDs verified in the pinned provider schema: repository `name`; collaborator
`repository:username`; branch protection `repository:pattern`; file
`repository/path/to/file` (append `:branch` for nondefault). CLI import also exists,
but use an explicit provider and preserve generated definitions privately until
reviewed. Declarative import does **not** mean "ignore all other properties":
provider defaults and omitted false-valued settings can produce resets. Inspect
all flags (issues/wiki/projects/merge methods/visibility/archiving/security etc.),
match existing values, use narrow temporary `ignoreChanges` only with documented
ownership boundaries, and require a no-change adoption preview. Never set existing
CODEOWNERS `overwriteOnCreate: true` as a shortcut: import/read/merge the current
file, preserve unrelated owners and inspect the diff. Do not rename existing
default branches using the sandbox's rename resource accidentally.

After successful adoption, remove only the `import` option (keep resource logical
name and properties stable) and verify a no-op preview. To intentionally create a
new repository, use an unused name and omit import only after owner review; never
interpret a failed import as permission to create. Add supported resources directly
to native YAML; no validator/source-code change is needed for first adoption or
additional repositories. Schema, explicit-provider, protection and personal-account
checks still apply. No compiler or automatic inventory is needed.

Private repositories remain within the all-personal-repository administrative
scope. This public control-plane repo can manage them if the owner knowingly
approves publication of their resource names/settings and resulting public update
logs. A repository being private does not automatically make its name confidential,
but YAML declarations, resource identifiers, diffs, and provider diagnostics can
expose inventory. Review that exposure before adoption. If names/settings/logs must
remain confidential, use a separate private inventory/project/repository/stack with
the same owner-gated pattern and scoped credentials; this is an option based on
confidentiality, not a blanket exclusion of private resources. Confirm paid plan
support for private branch protection/environments before adopting. Never publish
credentials, state, private contents, or confidential metadata in declarations,
outputs or logs; do not enable Pulumi debug output.

## 5. Daily operation and recovery

A main push requests owner approval for apply. Other branch pushes request owner
approval for preview. Secretless PR Validate remains separate.
Review branch source before releasing credentials to either mode.
Preflight uses the read-only workflow token to read the exact triggering branch's
current ref through the singular Git ref endpoint. It encodes Unicode, `#`, and
`%` in branch URLs. Missing, deleted, or stale heads block both modes.
No branch name enters shell code. Preflight logs only generic results on failure.

The pinned action passes `refresh: true` to Automation API preview options.
Preview runs `preview --refresh`, not a separate state-changing refresh command.
It must not create, change, or delete GitHub resources. Backend login, metadata,
locks, or other state bookkeeping can still use R2 credentials and perform writes.
Do not confuse backend activity with actual GitHub resource changes.
Main uses Automation API `up --yes --skip-preview --refresh`. There is no redundant
main preview approval, saved plan, stack creation, export, or artifact step.

Initialization, previews, and applies share one non-canceling concurrency group and one stack.
Preview/apply time out after 30 minutes. Initialization times out after 10 minutes. Pulumi backend locking adds another writer guard.
Never cancel an active update to make a newer run go first.
A branch can advance just after preflight. This is a point-in-time freshness guard,
not a branch lock. GitHub can replace pending runs, so not every commit executes.
Keep the freshness guard and re-dispatch the current branch when needed.

The configured R2 stack was initialized and historical provider-only previews
and the parent-verified apply above succeeded. Full repository adoption and
production resource policies remain separate. No GitHub Apps or Git backend are used.

On failure, withhold further approvals. Inspect safe logs and real remote state privately. A timeout can leave partial changes or a lock. Check no runner or
local Pulumi update is still active before considering lock recovery. **No automatic
force unlock**. An owner may use `pulumi cancel --stack NAME` only after confirming
all writers stopped, then `pulumi refresh --stack NAME` with review, followed by
preview and a freshly approved current-main update. Reverting source does not
undo changes already applied. Never blindly run destroy after a partial failure.

For drift, owner-authorized `pulumi refresh`/`preview --refresh` against the exact
backend/stack exposes real changes. CI applies with refresh too, and may reconcile
drift according to declarations; inspect unexpected drift before approval. There
is no unattended scheduled privileged drift job.

**Independent backup, owner operated (no new service):** before adoption, before
each risky update, and after each successful update, use the pinned CLI on a trusted
workstation to run `pulumi stack export --stack prod --file /PRIVATE/OFF-BUCKET/prod-TIMESTAMP.json`
against the exact canonical URL. Use a private encrypted local disk/removable
backup, outside this repo and outside R2; permissions owner-only, not a synced public
folder. Do not use `--show-secrets`. Record project/stack/lineage, timestamp, source
SHA, CLI version and checksum privately; preserve private stack configuration and
escrow the passphrase separately. Keep multiple dated copies and an offline copy;
make sure that exports are readable and hashes match. Rehearse recovery before approving CI. CI deliberately
does not publish exports; this backup cadence is an owner responsibility.

For state damage: disable applies, stop all writers, preserve a private export of
current state and surviving R2 history before changing anything. There is no R2
bucket-version recovery to rely on. On the trusted workstation, select the exact
backend/project/stack and verify the known-good off-bucket export's checksum,
lineage and passphrase. Owner-only `pulumi stack import --stack prod --file /PRIVATE/OFF-BUCKET/prod-TIMESTAMP.json`
is a real state write: review first, preserve the pre-import copy, and rehearse with
a separate disposable stack before any production incident. Then inspect refresh
and preview carefully before resuming approved updates. Restoring a checkpoint does
not undo GitHub changes; reconcile deliberately, never blindly destroy/recreate.
Loss of the bucket/stack requires a separate owner-reviewed stack recreation and
import procedure. Missing passphrase requires escrow recovery, not resetting the
stack. Local tests have not established remote export/import/restore or locking.

Resource removal is intentionally blocked by protect, including replacement.
To retire: explicit owner-reviewed PR decides archive versus delete, revokes only
intended grants, and removes protection **separately** with an audited preview.
Repository `archiveOnDestroy` is defense-in-depth, not permission to destroy.
Never automatically unprotect or force-unlock. Preserve historical state backups.
