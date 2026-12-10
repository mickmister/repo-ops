# Operator runbook

## 1. Bootstrap while disabled (owner only)

Leave `REPO_OPS_ENABLED` unset or `false`. The parent/operator creates the public
`mickmister/repo-ops` repository and remote; this project does not do so.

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
   environment protection where supported. Deployment branches/tags: **Selected
   branches and tags**, add a **branch** rule named exactly **main**; add **no tag
   rules**, no wildcards, and do not use "all branches". Confirm this configuration
   independently; merely naming an environment in YAML does not establish it.
3. Environment approval is required for **every run**, including pushes, retries,
   manual dispatch, and any future privileged preview. Never move the PAT to a
   repository secret available to ordinary workflows. Fork workflow-run approval
   is NOT environment approval. Never add `pull_request_target` or an admin PR
   preview. A malicious merged workflow can use privileged credentials after
   approval: owner review of workflow/script changes is the trust boundary.
4. Provision private versioned state storage externally as below, then initialize
   an existing stack. Create a dedicated expiring PAT. Configure environment
   inputs below. Confirm an unapproved deployment cannot reach secrets.
5. Only after all gates and backup/credential tests pass, set the **repository**
   variable `REPO_OPS_ENABLED=true`. Dispatch Apply on **main**, approve that exact
   run in `repo-ops-admin`, and verify the initial provider-only update has no GitHub
   resource changes. Do not approve stale queued deployments: preflight also
   rejects an approved SHA if it is no longer current main.

GitHub cannot self-approve a PR authored by the same user. The intended flow is an
agent-authored PR → owner approval → agent merge. A sole owner's own PR needs an
independent eligible reviewer or a deliberate, audited emergency protection
change; environment self-approval does **not** waive PR review. For bootstrap and
break-glass recovery, temporarily adjust protection only as the owner, record why,
restore it immediately, and re-run validation. Do not add permanent agent bypass.

## 2. State backend and exact inputs

**Provisional implemented baseline: AWS S3 with static runtime credentials, no
custom endpoint. This is not a user-selected storage provider.** No AWS account,
storage provider, or bucket has been supplied or selected. Owner selection remains
required input before enabling; the AWS instructions below apply only if the owner
chooses AWS S3. If a different S3-compatible provider is chosen, adapt and verify
endpoint/credential support first. This version
explicitly rejects all backend query parameters, so S3-compatible custom endpoints
are **not supported yet**. Do not silently point it at MinIO/R2/etc. A future change
must verify Pulumi's supported `endpoint`/path-style/TLS options for this CLI and
update preflight, tests, IAM, and documentation together. No credentials in URLs.

Externally create a dedicated bucket (or dedicated private prefix) with public
access blocked, versioning enabled, TLS-only access, server-side encryption,
restricted administrators and backup retention. Use a URL such as
`s3://YOUR-STATE-BUCKET/private/repo-ops` (not a real default). Keep **all** Pulumi
metadata/locks/history under this prefix and separate from reporting data/public
artifacts. Never use a public reporting bucket/prefix or broad object writer role.
Grant a dedicated state credential `s3:ListBucket` scoped to that prefix (including
its `.pulumi` subtree), `GetBucketLocation` if needed, and `GetObject`, `PutObject`,
`DeleteObject` under the prefix. Delete is needed for normal lock release. Add KMS
permissions only if required by chosen encryption. Validate actual least privilege
in the chosen AWS account; this repository does not claim a tested IAM policy.
Keep version deletion/restoration privileges with a separate recovery operator.

Git is for reviewed desired state, **not Pulumi state**. Checkpoints include IDs,
private inventory and sensitive metadata even when secret values are encrypted.
S3 gives Pulumi DIY locking, checkpoint/history and independent version recovery;
Git offers neither equivalent concurrent update locks nor safe private state in
this public repo. Do not commit/export state, private stack configs, saved plans,
logs or inventories; do not upload them as Actions artifacts. Ignore rules are a
backstop, not a secret scanner. Pulumi Cloud tokens are not needed.

Configure these names exactly:

| Location | Name | Value |
| --- | --- | --- |
| Repository variable | `REPO_OPS_ENABLED` | unset/`false` until fully bootstrapped, then `true` |
| Environment variable | `PULUMI_BACKEND_URL` | explicit `s3://bucket/private-prefix`, no query |
| Environment variable | `PULUMI_STACK` | existing unqualified DIY stack, e.g. `prod` |
| Environment variable | `AWS_REGION` | actual state bucket region |
| Environment secret | `STATE_ACCESS_KEY_ID` | dedicated prefix-scoped S3 access key |
| Environment secret | `STATE_SECRET_ACCESS_KEY` | corresponding secret |
| Environment secret | `PULUMI_CONFIG_PASSPHRASE` | nonempty high-entropy encryption passphrase; escrow offline |
| Environment secret | `REPO_OPS_PAT` | dedicated expiring user-authorized fine-grained PAT |

Static long-lived AWS key pairs are the baseline; session credentials are not wired
in this version. Optional future AWS OIDC must add `id-token: write` only to this
environment-gated job, use a pinned official AWS credentials action, restrict trust
to `repo:mickmister/repo-ops:environment:repo-ops-admin` with audience
`sts.amazonaws.com`, and retain the exact-main guards/environment branch rules.
Do not enable OIDC without testing trust/role policies; nothing here assumes it.

Install **Pulumi CLI 3.153.1** from its official release, verify its platform archive
against `pulumi-3.153.1-checksums.txt` obtained from that release, and install the
GitHub resource plugin `6.6.0`. Do not download/install an unpinned latest CLI.
On the owner's trusted workstation only, supply runtime variables through a secure
credential manager (no inline secret values in shell history, no shell tracing).
With `PULUMI_BACKEND_URL`, `AWS_REGION`, `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY`, and `PULUMI_CONFIG_PASSPHRASE` already exported:

```sh
# Only this explicit owner bootstrap creates the stack; CI must never do so.
pulumi login "$PULUMI_BACKEND_URL"
pulumi stack init prod --secrets-provider passphrase
pulumi stack select prod
# Keep generated Pulumi.prod.yaml private/ignored, including encryption metadata.
# Export GITHUB_TOKEN from secure storage only before owner-approved operations.
pulumi preview --stack prod --refresh
```

`stack init` is a backend write: it is a pending operator action, not a test that
has been performed. If the wrong backend/passphrase/stack is supplied, stop. CI's
`upsert: false` uses select-only and must fail if the stack is absent; it never
creates a stack or defaults to Cloud. Preflight rejects missing/blank credentials,
passphrase, backend, region or stack before the action starts.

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

Agent proposes YAML → secretless PR Validate → owner review → agent merge → Apply
waits for owner environment approval. Checkout is the immutable event SHA without
persisted credentials; after approval preflight uses the read-only workflow token
to compare SHA to current main and checks fixed owner/repo/ref/enable/input guards.
The PAT is used only inside this job. Apply refreshes then updates; the action uses
Automation API `up`, which passes `--skip-preview`. There is **no workflow plan
preview or separately approved saved plan**. Owner reviews source before releasing
credentials; use owner-only local preview if a detailed plan is needed. No
privileged PR preview is provided. Runs serialize with cancel-in-progress false,
a 30-minute timeout and Pulumi's backend locking; never cancel an active update to
make a newer run go first. Main could advance just after the freshness check; it
is a point-in-time check, not a GitHub branch lock. Each later run still requires
approval. GitHub may replace pending concurrency jobs; re-dispatch current main.

On failure: set enable false, withhold approval, inspect safe logs and real remote
state privately. A timeout can leave partial changes or a lock. Check no runner or
local Pulumi update is still active before considering lock recovery. **No automatic
force unlock**. An owner may use `pulumi cancel --stack NAME` only after confirming
all writers stopped, then `pulumi refresh --stack NAME` with review, followed by
preview and a freshly approved current-main update. Reverting source does not
undo changes already applied. Never blindly run destroy after a partial failure.

For drift, owner-authorized `pulumi refresh`/`preview --refresh` against the exact
backend/stack exposes real changes. CI applies with refresh too, and may reconcile
drift according to declarations; inspect unexpected drift before approval. There
is no unattended scheduled privileged drift job.

For state damage: disable applies, stop all writers, preserve current S3 versions
and history, identify the matching checkpoint using Pulumi stack history and bucket
version history, and restore only under an owner incident plan. Use private local
`pulumi stack export`/`import` or restore a known-good object version as appropriate,
with backup and schema/lineage checks. Never publish exports. Locks/history alone
are not a backup: test bucket-version restore and passphrase escrow separately.
State restoration does not restore GitHub contents/settings; refresh and inspect
preview before resuming. Missing passphrase requires escrow recovery, not resetting
the stack.

Resource removal is intentionally blocked by protect, including replacement.
To retire: explicit owner-reviewed PR decides archive versus delete, revokes only
intended grants, and removes protection **separately** with an audited preview.
Repository `archiveOnDestroy` is defense-in-depth, not permission to destroy.
Never automatically unprotect or force-unlock. Preserve historical state backups.
