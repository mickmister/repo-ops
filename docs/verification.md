# Verification record and limits

## Current declarations and verification limits

The root declares four native `github:index/repository:Repository` resources alongside the
unchanged `mickmister` provider (`6.6.0`) and three collaborator grants. Scope is
those managed grant targets plus `repo-ops`, not all GitHub-account-owned repos.
The baseline import apply succeeded in run `49497640599` at `0bd60fb`.
It reports `4 imported` and `5 unchanged`. The preview-comment and invitation-acceptance
steps correctly skipped. A read-only GitHub check confirmed the baseline merge flags
and default branches after the apply.
This update removes import options, declares auto/squash true and merge/rebase false
on all four repositories, and restores non-main previews with main-only applies.
Local checks passed: all 67 tests, pinned provider-schema and workflow validation,
actionlint, and `git diff --check`. The expected next preview is three repository
updates and six unchanged resources. No final-policy preview or apply ran locally.
The [runbook table](../RUNBOOK.md#repository-adoption-stage) records parent-supplied
public API observations for adoption, confirmed by the post-apply check. All four resources
use exact short names, explicit `${github}`, `protect: true`, and stable logical
IDs. Properties contain only `name` and the four merge flags. The other 29 of 34
pinned schema inputs are explicitly ignored with a separate list per repository;
no default branch, visibility, description, or guessed defaults are declared.
Only the intended merge-setting updates are expected in the next preview.
Singular grants remain non-authoritative and preserve unrelated collaborators.

### Pinned import semantics

Actual public CLI source, not latest import documentation:
https://github.com/pulumi/pulumi/blob/v3.153.1/pkg/resource/deploy/step.go#L1415-L1464
(`ImportStep.Apply`). The parent retrieved the exact public source, inspected here.
It calls `processIgnoreChanges(s.new.Inputs, s.old.Inputs, s.ignoreChanges)` before
provider `Check` (with `Olds: s.old.Inputs`) and `diffResource`. A nonempty diff
warns **"importing this resource will fail"** in preview and errors on actual apply.
Thus preview success with that warning is not approval evidence. Newer docs that
say import-and-update do not establish behavior for pinned CLI **3.153.1**.

The temporary route applied exact branch `repo-ops-r2-agent` with owner approval
before PR #3 merged. That apply completed baseline adoption. This final update in
the same PR restores main-only routing, removes `import`, and sets the final flags,
retaining stable IDs and the ignore boundary. Existing refresh-enabled updates
preserve unrelated imported settings. Final-policy enforcement still needs a reviewed
branch preview and approved main apply. Capability does not opt every
PR into auto-merge or bypass existing required reviews/checks.

The root-specific tests compare repository coverage with collaborator targets plus
self, verify stable IDs/final merge policy/ownership without import options, and compare every ignored name
against the pinned schema complement. Schema input-set changes require review.
These test-only checks leave the general validator's valid native adoption feature
intact, rather than restricting arbitrary projects or inventing a generator.

### Adoption-stage local checks

Hosted run `49479131728` failed before import discovery because the Pulumi YAML
runtime rejected alias nodes. The shared list aliases were replaced with explicit
lists. The local loader now rejects aliases before PyYAML resolves them, with a
regression test that distinguishes aliases from quoted wildcard strings.

A local native check reproduced that failure with the original configuration and
passed package discovery for the explicit-list configuration using CLI `3.153.1`
and provider `6.6.0`. It ran `pulumi install --no-dependencies` in a network
namespace with loopback only, an isolated home, and no inherited credentials.
Both public archives matched the existing pinned hashes. No backend login,
Pulumi program, preview, import, update, or GitHub resource operation ran.

- Public pinned schema/actionlint downloads: both checksums passed.
- `PYTHONDONTWRITEBYTECODE=1 python3 scripts/validate.py`: passed both native YAML
  projects, pinned schema, and unchanged workflow checks.
- `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v`: **67 passed**,
  including alias rejection, root adoption checks, and existing native-adoption coverage.
- `.cache/actionlint -shellcheck= .github/workflows/*.yml`,
  `bash -n scripts/*.sh`, and `git diff --check`: passed.

No live storage, credentials, authenticated API, hosted preview/apply, commit,
push, or merge was used. The historical root smoke was not run or changed.
Workflow routing, reporting, invitation acceptance, CLI/provider pins, and existing
grant declarations are unchanged. These checks are not actual adoption evidence.

## Earlier grant-stage evidence (historical)

The following records predate the four repository imports.

Parent read-only bot observations found all three public/nonarchived, with
`admin=false` and `push=false`. Defaults remain `vk/46e5-vd-multi-instanc` for the
first two and `main` for `workspace-nuggets`. No local admin inventory or secret
probe was performed. These observations do not establish owner PAT capability.

Parent verified historical reporter **SUCCESS** in
[run 49447173213](https://github.com/mickmister/repo-ops/actions/runs/49447173213)
at `5f1ff66`, including the actual
[PR comment](https://github.com/mickmister/repo-ops/pull/3#issuecomment-7721580772).
Its **+2 denotes stack and provider state records, not two repositories**; no
`up` ran. This is hosted reporter success for the prior provider-only root, not
live proof of these new grants. Parent subsequently verified Apply **SUCCESS**
in [run 49454416483](https://github.com/mickmister/repo-ops/actions/runs/49454416483)
at `f281e9e`, including step states. No detailed provider log is asserted here.
Parent subsequently verified **SUCCESS** in
[run 49465396296](https://github.com/mickmister/repo-ops/actions/runs/49465396296)
at `190d2ee037bedbbd39a5e9e8c2dc00f0a97f3bb9`: provider logs showed
`Resources: 5 unchanged`, and acceptance reported `matched=3 accepted=3`.
Parent bot API checks now show `push=true`, `admin=false` on all three repositories.
These are actual prior-run results, not a new run for this cleanup. Parent handles
publication and protected approval; no new hosted apply or acceptance ran here.

Before the temporary adoption route, the centralized workflow routed exact `refs/heads/main` to apply then
success-only acceptance in the same job; every other valid branch previews and
reports a redacted PR comment. Input-free dispatch follows identical routing.
Preview sends no invitations and never receives the bot PAT. Retry is a newly
approved rerun of the central main job, potentially no-op apply then no pending
invitations; there is no separate acceptance workflow. The unchanged stdlib script
uses the explicit three-repository allowlist, verified bot classic `repo:invite`
token and builtin current-head read token; no owner/storage credentials enter
acceptance. See RUNBOOK for filtering, bounded pagination, fail-closed 404 retry,
and independent stage results. Full repository adoption/policies remain separately planned.
GitHub's open-invitations list can omit the optional `expired` field. The pass
accepts eligible entries when it is absent or false, and rejects true or malformed values.
Current validation uses static schema/policy checks and mocked tests. The optional
historical provider-only fixture smoke intentionally refuses this root; it was
not loosened or executed against the grants.

### Earlier grant-stage local checks (historical)

- `bash scripts/fetch-validation.sh`: fresh public pinned schema and actionlint
  downloads, both checksum checks passed.
- `PYTHONDONTWRITEBYTECODE=1 python3 scripts/validate.py`: passed native YAML,
  pinned provider-schema, and workflow checks with the current grants.
- `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v`: all **63
  tests passed**, including acceptance, idempotence, token isolation, optional expiry,
  API failures, and workflow mutation tests.
- `.cache/actionlint -shellcheck= .github/workflows/*.yml`: passed, no diagnostics;
  ShellCheck disabled.
- `bash -n scripts/*.sh` and `git diff --check`: passed.

These are local/static/mocked results only. No live Pulumi, storage, credential
access, authenticated API, invitation, commit, push, or hosted preview ran here.
The apply workflow and validator enforce main-only successful acceptance and
non-main preview reporting. Reporter code, acceptance script, root declarations,
bootstrap, and historical smoke script remain unchanged.

## Preview comments and successful provider-only preview (historical)

The approved [run 49421916247](https://github.com/mickmister/repo-ops/actions/runs/49421916247), job `152124268294`, succeeded at `99e3c8c`.
It used CLI `3.153.1` and GitHub provider `6.6.0` against the initialized R2 stack.
The preview proposed exactly two creations: `pulumi:pulumi:Stack` and `pulumi:providers:github`.
It proposed no GitHub repository resources. No apply ran.
This establishes provider-only preview, not repository adoption, write permission, lock contention, or recovery.

The comment implementation keeps push-triggered preview and main-push apply.
The approved job adds `pull-requests: write` to the built-in workflow token for comment requests.
It passes that token under a different name from the provider's owner PAT.
The reporter explicitly sanitizes stdout before an API call. See RUNBOOK for supported forms and limits.
It checks an open same-repository PR by exact source branch and SHA, then rereads the branch and PR before writing.
The reporter identifies its workflow-bot comment and rejects stale run IDs or attempts.
No matching PR means no comment. Main apply and skipped preview steps cannot report.

The pinned action fixtures show that successful preview stdout becomes the `output` step output.
The action sets that output after the command resolves, so failure output is not guaranteed.
Failure comments report unavailable details honestly. There is no second preview for reporting.
Static checks enforce diff output, disabled color, suppressed stack outputs, disabled action-native comments, and exact reporting credentials.
Mocked tests cover redaction, encoded values, HTML, Unicode length limits, stale or closed heads, pagination, comment ownership, and API failures.
No hosted comment test ran as part of those local checks. Subsequent parent-verified
hosted reporter success at `5f1ff66` is recorded above, separately from the new grants.

Parent inspection of actual hosted run **49437202936**, job **152177167312**, found the Pulumi step successful
with exactly two stack/provider creations proposed, but the reporter failed within 0.05 seconds and posted no comment.
Masked logs showed valid JSON stdin preview data. Parent reproduced the deterministic cause with synthetic values:
the configured backend's `repo-ops` component collided with the reporter's own public marker/run stamp/run URL.
The old whole-body metadata scan withheld the diff, then rejected the same public header on the fallback before API use.
This records the failed hosted reporter and successful preview, not hosted proof of the fix below.

### Reporter transport hardening and final local checks

Raw stdout no longer enters `PREVIEW_OUTPUT` in the runner environment (which could fail Linux's per-string
exec limit around 128 KiB before Python starts). The workflow uses only
`${{ toJSON(steps.pulumi.outputs.output || '') }}` as data in a single-quoted heredoc to Python stdin.
This is JSON serialization, not shell/Python code interpolation. JSON strings escape ASCII newlines,
so the value cannot supply a standalone heredoc delimiter. Shell expansion is disabled in the heredoc.
No raw diff artifact, export, plan, or separate output file is created. The runner's generated script is local.

Public, unauthenticated sources inspected for this choice:
- [GitHub expression reference](https://docs.github.com/en/actions/reference/workflows-and-actions/expressions):
  `toJSON(value)` returns JSON; empty-string fallback uses the documented `||` operator.
- [Runner ToJson.cs](https://github.com/actions/runner/blob/main/src/Sdk/DTExpressions2/Expressions2/Sdk/Functions/ToJson.cs):
  string values use `JsonUtility.ToString(value.Value)`; pretty-print newlines are for collections, not scalar strings.

Local tests exercise the exact workflow shell shape with JSON scalar serialization, including 300,000 ASCII characters,
newlines matching the delimiter, quotes, backticks, `$()`, `${HOME}`, backslashes, CRLF, and Unicode separators.
These tests do not execute the hosted runner's expression evaluator. Runner expression/output limits remain applicable
and could fail before the helper starts. The helper accepts at most 2 Mi JSON characters; larger data yields a fixed
unavailable diff/counts notice rather than a partial diff. Malformed JSON fails the reporter without publishing raw data.

Redaction supports HTML-escaped known forms. Each sanitization pass scans every original start position with
lookahead, selects the longest known form at a shared start, and merges overlapping spans before replacement.
This removes the union of original crossing, chained, and same-position nested matches rather than leaving a
sensitive suffix/prefix when an earlier match consumes an overlap. Publication-level FakeAPI regressions exercise
success and failure outcomes with raw, percent/form, JSON, HTML, and padded/unpadded standard/URL-safe base64 overlaps.
They assert the exact redacted diff and absence of sensitive fragments, not just absence of complete secret values.
After formatting/truncation, credentials and their supported variants are checked across the entire final body,
including its generated public header, both as formatted and HTML-decoded text. Private backend/stack/account
metadata checks exclude only the exact leading deterministic generated header; its exact prefix is validated and
only that leading length is sliced. The entire remaining payload (including counts, notices, replacement labels,
and footer) receives all metadata and credential checks. Header strings repeated in the diff are never exempt.
Full backend URL, components, account, and stack remain redacted in the diff even when equal to public repo facts.
The fallback receives the same checks before API use; a credential equal to `repo-ops` or `Pulumi` prevents all API calls.

New publication regressions use synthetic `s3://repo-ops/private/repo-ops` backend paths with the existing endpoint
query. They exercise both outcomes, create/update, supported encoded values, empty/unavailable output and withheld
fallback, exact public marker/run-link preservation, repeated-header rejection, notices/footer checks, and credential
collisions across all credential inputs. Existing crossing/chained encoded overlap tests remain unchanged.
Fixed safe diagnostics distinguish input/identity/redaction/PR lookup/comments/head/publication without raw errors.
This is not a guarantee for arbitrary encodings, unknown secrets, or nonsecret private inventory.

Historical reporter-change local results:
- `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v`: **50 tests passed**.
- `PYTHONDONTWRITEBYTECODE=1 python3 scripts/validate.py`: pinned provider-schema/native-YAML and workflow checks passed using freshly downloaded public checksum-verified schema/tool cache.
- `.cache/actionlint -shellcheck= .github/workflows/*.yml`: passed, no diagnostics (ShellCheck disabled).
- `git diff --check`: passed.

Only public source retrieval and local/mocked checks ran during that local implementation.
No authenticated API, Pulumi, storage, adoption, invitation, or hosted comment operation ran locally.
The earlier provider-only preview alone was not comment proof; the subsequent parent-verified
actual reporter comment is recorded separately above.

## Published pins and upstream semantics

Public unauthenticated retrievals verified during implementation; no PAT used:

| Component | Pin / evidence |
| --- | --- |
| Pulumi CLI | `3.153.1`, published release `https://api.github.com/repos/pulumi/pulumi/releases/tags/v3.153.1`; platform archives and checksums are published there |
| GitHub provider | `6.6.0`, published `pulumi/pulumi-github` release and schema at the exact tag below |
| Pulumi action | `pulumi/actions@8582a9e8cc630786854029b4e09281acd6794b58`, resolved official `v6` ref via GitHub API |
| Checkout | `actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683`, resolved official `v4.2.2` ref via GitHub API |
| actionlint | `1.7.7`, Linux amd64 archive SHA256 `023070a287cd8cccd71515fedc843f1985bf96c436b7effaecce67290e7e0757`, checked against published release checksum |
| PyYAML | `6.0.2`, CPython 3.12 Linux x86_64 wheel hash in requirements verified using PyPI release metadata |

Native YAML AST source (not an invented JSON/YAML format):
https://github.com/pulumi/pulumi-yaml/blob/v1.12.0/pkg/pulumiyaml/ast/template.go

Its `ResourceDecl` defines `type`, `properties`, `options`; `ResourceOptionsDecl`
contains `Import`, `Protect`, `Provider`, `Version` and `DependsOn`. Native spelling
is `options.import`, not `importID`, and `options.protect`, not a property sent to
GitHub. Root configuration uses native `config`. Reference:
https://www.pulumi.com/docs/iac/languages-sdks/yaml/yaml-language-reference/

The CLI release supplies the YAML language runtime. No Node/Python Pulumi project
or custom compiler is introduced. The bounded validator permits only the subset
used here and checks property types against the pinned provider schema. It does
not replace Pulumi engine parsing, interpolation/type resolution, or a real plan.

Provider schema:
https://raw.githubusercontent.com/pulumi/pulumi-github/v6.6.0/provider/cmd/pulumi-resource-github/schema.json

SHA256: `85f5eeb018214e5253adf1d48e4508044ae8324cc83243b77a593c6134ca4d73`.
This verifies all example tokens/inputs and nested review options, `branchDefault`
rename support, personal `push` restriction, repository `archiveOnDestroy`, and
import ID formats documented in RUNBOOK. No invented default production resources.
Schema acceptance alone does not establish personal-account support: the initial
example incorrectly included organization-only dismissal restrictions. R1 removed
`restrictDismissals`/`dismissalRestrictions` and added an account-type check and
regression cases (including false/empty inputs, which must also be omitted).
GitHub explicitly limits user/team dismissal restrictions to organizations:
https://docs.github.com/en/rest/branches/branch-protection?apiVersion=2022-11-28
and
https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/managing-a-branch-protection-rule
Owner CODEOWNERS approval, stale dismissal, and admin enforcement remain; personal
repositories do not offer owner-exclusive review-dismissal control.

Action source:
https://github.com/pulumi/actions/blob/8582a9e8cc630786854029b4e09281acd6794b58/src/main.ts
selects `LocalWorkspace.selectStack` when `upsert` is false, not create-or-select.
Its `action.yml` documents backend URL, refresh and PR/summary output switches.
Automation API implementation:
https://github.com/pulumi/pulumi/blob/v3.153.1/sdk/nodejs/automation/stack.ts
uses `up --yes --skip-preview` for main. For non-main branches, the action calls
`stack.preview(config.options)`. Its `src/config.ts` maps `refresh` into those
options. CLI 3.153.1 `Stack.preview` appends `--refresh` when that option is true.
Thus branch runs use `preview --refresh`, not a separate `stack.refresh` call.
Main runs use `up --refresh` without another preview approval. No privileges enter
PR validation. Preview does not write GitHub resources, but backend metadata and
lock activity can still write to R2. Branch code receives the admin PAT after
approval, so preview is not a sandbox.

Protection semantics: Pulumi `protect` prevents deletion/replacement, not in-place
changes. Removing a declaration remains a protected deletion attempt until the
owner deliberately unprotects. Import is adoption with matching desired inputs,
not default-preserving discovery. See
https://www.pulumi.com/docs/iac/concepts/options/protect/ and
https://www.pulumi.com/docs/iac/concepts/options/import/ .

## Successful bootstrap and manual-only initialization

The earlier approved preview failed at `selectStack` because the configured stack was not found.
The owner then approved [bootstrap run 49416590088](https://github.com/mickmister/repo-ops/actions/runs/49416590088), job `152106138377`.
Its logs show checkout of `7a08c71`, installation of CLI `3.153.1`, and successful empty stack initialization.
No Pulumi program or GitHub resource operation ran. This proves the configured CI path can initialize state in R2.
It does not prove provider preview, concurrent locking, or recovery. Those checks remain pending.
Inspect a suspected existing stack privately before creating anything.

The temporary push trigger is removed after that successful run.
`.github/workflows/initialize-stack.yml` accepts only manual dispatch, with no inputs.
The job and shared identity guard reject pushes, PR events, and tags.
`scripts/bootstrap.py` calls `preflight.check_identity(env, dispatch_only=True)`.
It still rejects any `PULUMI_COMMAND` override. Storage, current-head, version, and fixed CLI-only initialization guards remain unchanged.
It uses exact `repo-ops-admin` approval and the shared `repo-ops-admin-apply` concurrency group.
It rejects tags and wrong repository, owner, or event values.
After approval, shared preflight code checks branch identity, storage inputs, and the exact current branch SHA.
Normal branch preview/main apply retains its command routing and required owner PAT.
Bootstrap needs only the read-only workflow token for its branch-head request, not either PAT.
The CLI receives an allowlist of storage credentials and isolated local configuration, with no GitHub token.

The official action remains pinned to `8582a9e8cc630786854029b4e09281acd6794b58`.
Public pinned `src/config.ts` defines `installationConfig` with `command: rt.Undefined` and a version string.
`makeInstallationConfig` converts an omitted command to `undefined`. This configuration does not require a stack.
Pinned `src/main.ts` installs the CLI and returns when that configuration succeeds.
The initialization workflow supplies only `pulumi-version: 3.153.1` to the action.
It omits command, stack-name, backend URL, and credentials from the installation step.

Offline tests retain the exact public sources in `tests/fixtures/` and bind their bytes to SHA256:

- `action-config.ts`: `dcfe9fa5492a58711f5edf4fb86e11b68a36e822f00eda5a3057409af493e614`.
- `action-main.ts`: `b4b658f649941aa78219b2dcc1bebbd3d86d67d084605a1aa73343eab0ed86b5`.

These fixtures support tests only. They add no runtime download or runtime pin.
Source URLs use the action SHA under `https://raw.githubusercontent.com/pulumi/actions/`.
Public CLI source `v3.153.1/pkg/cmd/pulumi/stack/stack_init.go` confirms the `--stack` flag for `stack init`.
The script checks exact `v3.153.1`, logs in to the canonical backend, and calls:

```text
pulumi stack init --stack PULUMI_STACK --secrets-provider passphrase --non-interactive
```

`PULUMI_STACK` above denotes the configured secret value, not a literal name.
The script captures subprocess output and emits generic stage diagnostics only.
A failed init, including an existing stack, stops without further operations.
There is no select-failure fallback and no change to normal `upsert: false`.
Successful init writes initial metadata/empty state and can create private local stack configuration.
It does not run the program or manage GitHub resources.
There are no exports, saved plans, outputs, artifacts, state commits, or upload steps.

GitHub requires the workflow definition on the default branch for future manual dispatch.
Manual initialization and preview/apply share one concurrency slot.
If preview or main Apply holds the slot while awaiting approval, cancel that run only before Pulumi starts.
Withholding approval alone can block initialization. Then approve the reviewed `Initialize stack` run with the existing environment secrets.
Do not cancel active writers or force unlock. Wait for active operations to finish.
Avoid competing pushes during bootstrap. Pending runs can supersede each other. Rerun initialization if its pending run is replaced.
The stack now exists. Run branch preview and approve that run separately.
If main Apply was canceled, start or rerun it separately after reviewing preview, then approve it.
Initialization fails if the stack exists, by design. Pushes no longer attempt initialization.
No enable flag or new GitHub App is used. Reviewer `mickmister` and no administrator bypass remain required.

Local checks for this initialization change:

- `python3 scripts/validate.py`: passed, including the new bootstrap workflow validator.
- `python3 -m unittest discover -s tests -v`: all 27 tests passed.
- `.cache/actionlint -shellcheck= .github/workflows/*.yml`: no diagnostics.
- `python3 -m compileall -q scripts tests`: passed.
- `bash -n scripts/*.sh`: passed.
- `git diff --check`: passed.

Cached schema/actionlint tools came from sibling `repo-ops-bootstrap` and matched their pinned hashes.
Initial actionlint extraction failed because the filesystem was full. The truncated binary failed to run.
The final checks used the complete sibling binary through a local cache symlink.
Its SHA256 matched the binary streamed from the checksum-verified archive. The final actionlint run passed.
Tests mock CLI processes for exact argv, absent/invalid storage inputs, version mismatch, login failure, and init failure.
They also cover existing-stack diagnostics, timeout/exception suppression, no later mutation, and no PAT requirement.
Event tests accept manual dispatch on main and nested branches.
They reject all pushes, PR events, schedules, tags, and malformed dispatch before any API fetch or CLI call.
Workflow mutation tests reject changed triggers, approvals, concurrency, checkout, pins, secrets, and failure bypasses.
All existing schema, R2, routing, and secretless PR tests remain.
No native engine smoke was repeated. Local tests mock APIs and CLI operations.
The separately approved initialization and subsequent provider-only preview are recorded above.

## Branch preview and main apply checks (prior change)

Every branch push matches `branches: ['**']`, including nested names. Tags do not
match. The job rejects deleted pushes before environment approval. Dispatch has
no mode inputs and follows the selected branch. Both modes use `repo-ops-admin`.
Only exact `refs/heads/main` maps to `up`. Valid non-main branch refs map to
`preview`. There is no enable flag or replacement switch.

Preflight uses Git's `check-ref-format` semantics instead of an ASCII allowlist.
It binds the command to the actual `GITHUB_REF`, rejects unsupported events, and
requires all credentials. It reads the singular `/git/ref/heads/...` endpoint with
the read-only workflow token. It encodes special characters without shell
interpolation. Exact response ref, commit type, and SHA must match.
Failures emit a generic message, without backend URL, stack, or API diagnostics.
GitHub's implicit `success()` condition blocks the action if preflight fails.

All Pulumi operations share one non-canceling concurrency group and one stack.
GitHub can replace pending runs. This does not guarantee execution of every
commit. The freshness guard remains necessary and is not a branch lock.

The parent reported environment reviewer `mickmister`, self-review prevention off,
and administrator bypass off. The reported selected branch rule permits only `main`,
ID `70419776`. The bot has Write access, not admin. The owner must set
`Deployment branches and tags` to `No restriction` in the UI.
Keep reviewer `mickmister`, self-review prevention off, and administrator bypass off.
This permits all branch names at the environment layer, including arbitrary slash depths.
No branch-pattern depth coverage or recursive matching proof is required.
It also removes environment-level tag filtering. This workflow excludes tags through
its branch-only push trigger and job/preflight ref guards, not environment policy.
Future workflows that use this environment need equivalent tag guards.
No remote setting changed or live environment test ran here. See RUNBOOK for owner setup.

Local verification uses the pinned schema and actionlint cache from sibling
`repo-ops-secrets`. The validator and negative tests cover exact routing, trigger
and job guards, immutable checkout, input wiring, missing credentials, preflight
failure bypasses, stale or absent branch heads, and special-character URLs.
Existing provider schema and R2 URL cases remain in place.

Local results for this change:

- `python3 scripts/validate.py`: passed.
- `python3 -m unittest discover -s tests -v`: all 17 tests passed.
- `.cache/actionlint -shellcheck= .github/workflows/*.yml`: no diagnostics.
- `python3 -m compileall -q scripts tests`: passed.
- `bash -n scripts/*.sh`: passed.
- `git diff --check`: passed.

The reused schema and actionlint archive matched their pinned SHA256 hashes.
The mocked HTTP test confirms the encoded exact-ref request and generic failure
output for a deleted branch. These are local tests, not live API evidence.

These checks do not run GitHub Actions or prove environment configuration.
No credentials, authenticated APIs, providers, or storage operations are used.
The native engine smoke does not need repetition for this workflow change.
Earlier smoke results remain historical evidence, not new results.
Live authenticated preview requires an existing R2 stack.
The owner can use the separate approved initialization workflow described above if the intended stack is absent.
Those earlier local checks did not establish live preview or bootstrap success.
The subsequent successful bootstrap and provider-only preview are recorded above.

Review the exact branch workflow and program before approval. Non-main preview
receives the same admin PAT as main apply. Public logs can show nonsecret private
metadata. Keep the public inventory approval described in README and RUNBOOK.
Production adoption and production resource policies remain pending. Invitation
acceptance is now wired as documented above; live acceptance remains unverified.
Native squash auto-merge remains the merge path. No workflow merges PRs.

## R2 compatibility evidence (prior adaptation)

Inspected actual public pinned sources, not latest-driver documentation:

- Pulumi `v3.153.1` [`pkg/go.mod`](https://github.com/pulumi/pulumi/blob/v3.153.1/pkg/go.mod)
  pins **gocloud.dev v0.37.0**, AWS SDK v1 **v1.50.36**, S3 SDK v2
  **v1.53.1**; there is no go-cloud replacement.
- [`pkg/backend/diy/backend.go`](https://github.com/pulumi/pulumi/blob/v3.153.1/pkg/backend/diy/backend.go)
  imports `s3blob`, passes the URL to `blobmux.OpenBucket`, and applies the path
  as a `blob.PrefixedBucket` prefix.
- [`go-cloud v0.37.0/blob/s3blob/s3blob.go`](https://github.com/google/go-cloud/blob/v0.37.0/blob/s3blob/s3blob.go)
  `urlSessionOpener.OpenBucketURL` selects SDK v1 by default, creates the session
  from query parameters, then applies remaining options through `URLOpener`.
- [`go-cloud v0.37.0/aws/aws.go`](https://github.com/google/go-cloud/blob/v0.37.0/aws/aws.go)
  `ConfigFromURLParams` accepts `region`, `endpoint`, `disableSSL`,
  **`s3ForcePathStyle`** and `awssdk`; `UseV2` defaults to v1. The v2 parser does
  **not** accept that path-style option. Therefore use the default v1 with
  `region=auto`, HTTPS account endpoint and `s3ForcePathStyle=true`; no SDK
  selector is needed. Preflight deliberately allows only these three parameters,
  rejects even supported-but-unneeded `awssdk`, `profile`, `disableSSL`, encryption
  options, and prevents duplicate/unknown parameters or arbitrary destinations.
  URL query values are decoded once by Go's URL query parser; literal HTTPS or
  standard percent-encoded endpoint values are accepted, not encoded keys/paths.

Cloudflare's official [S3 compatibility matrix](https://developers.cloudflare.com/r2/api/s3/api/)
was retrieved and checked: account endpoint `https://<ACCOUNT_ID>.r2.cloudflarestorage.com`,
region `auto`; implemented ListObjects/ListObjectsV2, Head/Get/Put/Copy/DeleteObject
and multipart operations. Get/PutBucketVersioning, bucket policy/ACL and Object Lock
APIs are not implemented. The [R2 token guide](https://developers.cloudflare.com/r2/api/tokens/)
confirms Object Read & Write bucket scoping and generated S3 Access Key ID / Secret
Access Key. No prefix-scoped token or AWS IAM policy is claimed. Only default global
jurisdiction is supported here. Account/bucket/prefix (and any need for another
jurisdiction) are operator inputs, not provisioned resources.

### Prior R2 adaptation checks (historical)

- `bash scripts/fetch-validation.sh`: public pinned schema/actionlint checksums OK.
- `python3 scripts/validate.py`: passed both native projects/workflow checks.
- `python3 -m unittest discover -s tests -v`: **12 tests passed** (the prior 10
  retained plus canonical R2 and adversarial URL suites). Cases cover missing
  account/URL/credential inputs; wrong account/host, downgrade, jurisdiction,
  bad region, unknown/duplicate/missing parameters, SDK/TLS/profile overrides,
  traversal/encoding/userinfo/bucket/port confusion; exact shared URL, account,
  fixed `auto` region and R2 secret mappings in both workflow consumers.
- `.cache/actionlint -shellcheck= .github/workflows/*.yml`: no diagnostics.
- `python3 -m compileall -q scripts tests`, `bash -n scripts/*.sh`,
  `git diff --check`: passed.
- `bash scripts/offline-engine-smoke.sh`: rerun passed on CLI v3.153.1 with exactly
  stack/provider creations in native preview, network-isolated and fake credentials.

No fake-S3 loopback test was added: the source establishes option compatibility,
not live R2 behavior. **No remote R2 login, stack creation, write/list/read/delete,
lock contention/release, export/import or restore test has run.** These remain
explicit owner gates with actual bucket-scoped keys before approving CI. Never infer
remote locking/backup protection from the local engine smoke or Python tests.

## Earlier foundation checks (historical, before R2 adaptation)

- `bash scripts/fetch-validation.sh`: fresh public schema and actionlint downloads,
  both checksum checks passed.
- `python3 scripts/validate.py`: both projects and privileged workflow passed.
- `python3 -m unittest discover -s tests -v`: **10 tests passed**, with subcases for
  missing inputs, stale SHA, wrong owner/repo/ref/event, Cloud/file/endpoint URLs,
  stack path, environment removal, PR privileged trigger, tag trigger, cancellation,
  credential persistence, mutable action ref, auto stack creation, schema typos,
  invalid personal roles, missing protect, and secretless PR channel. New cases
  reject org-only dismissal controls and accept deliberately imported YAML resources
  through both `project` and `main` without validator edits, then reject missing
  protection. The exact-root-resource assertion was removed; the root remains
  provider-only by configuration, not a hard-coded adoption prohibition.
- `.cache/actionlint -shellcheck= .github/workflows/*.yml`: passed, no diagnostics.
- `python3 -m compileall -q scripts tests`: passed.
- `git diff --check`: passed (initial project files are untracked; no commits made).
  A separate Python line scan checked all 15 delivered source files, including
  untracked files, for trailing whitespace: passed.
- `bash -n scripts/*.sh`: passed.
- `bash scripts/offline-engine-smoke.sh`: actual network-isolated native preview
  passed; details below.

Local Python was **3.11.2 with preinstalled PyYAML 6.0**. The CI-specific Python
3.12/PyYAML 6.0.2 hashed install was not executed on this host. Public metadata hash
was checked; CI execution remains a deployment gate. Shellcheck was not run.

## Actual offline engine smoke test (revision 3, historical provider-only root)

Ran `bash scripts/offline-engine-smoke.sh` successfully on this Linux host. It
fetches two bounded public release archives (about 87.4 MB CLI + 11.0 MB provider),
extracts only the CLI/YAML runtime, and installs the pinned provider locally.
CLI archive SHA256, matched against the official release checksum:
`515ad3482823ea2c3d25b7e9b5e6c700c5cb519337405e4b3fc9cce811bf7705`.
The provider release checksum file publishes **SHA1**, not SHA256:
`97f59ae98af0265ffc23ecc794dbafa590560af1`; after matching that published digest,
computed and pinned local SHA256:
`d06bef2a56541c1402e9d84cc178f9038893ce29c5a523e4e5f6b3f51e321d13`.
An initial SHA256 comparison to the 40-character provider digest failed; recognizing
and verifying its actual SHA1 format resolved that check (not a hash bypass).

At that historical revision, the script copied only the original provider-only `Pulumi.yaml` into a disposable
temporary directory. It runs CLI **v3.153.1** inside `unshare -Urn` with loopback
up for engine/plugin RPC, no external interfaces/routes, and `env -i` with isolated
HOME/PULUMI_HOME, explicit fake GitHub token, and disposable test passphrase.
Automatic plugin acquisition is disabled. Namespace failure aborts; there is no
networked fallback. No inherited real credentials are passed to Pulumi.

Commands inside isolation: `pulumi version`, `plugin install resource github
6.6.0 --file ...`, `login file://.../state`, `stack init offline --secrets-provider
passphrase --non-interactive`, and `preview --stack offline --non-interactive`.
Result: successful native preview of exactly two creations (synthetic stack and
GitHub provider), no GitHub repository resources. Temporary local state/config is
removed by the exit trap; archives remain ignored in `.cache/`. No `up` was run.
This proved the historical provider-only root's native YAML parsing/runtime/provider registration in preview;
it does **not** prove the disposable example, import behavior, remote APIs, S3,
actual token permissions, environment enforcement, or a live update. The smoke
script intentionally refuses non-original roots, including the current three grants;
this restriction is only for the isolated smoke fixture, not normal YAML validation.
It no longer applies to the current root and must not be loosened for these grants.

## Original foundation limits (historical; subsequent evidence recorded above)

The pinned CLI/YAML runtime/provider were executed in a **network-isolated local
preview** as detailed below, not against S3 or GitHub. No authenticated GitHub
request, production storage provisioning, secret access, remote resource creation,
environment setting, commit or push occurred. Some exploratory upstream
source URLs returned 404; those were not used as evidence.

Cloudflare R2 is selected; actual account/bucket/prefix and jurisdiction requirements
are still owner inputs. The default global custom endpoint is now supported, not
arbitrary S3-compatible endpoints. Private repositories remain in scope if the owner
approves public inventory/log exposure; separate private inventory is optional when
confidentiality requires it.

Pending owner proof: private R2 bucket/public access OFF, bucket-scoped Object Read
& Write keys, actual R2 login/read/write/list/delete and lock release/contention;
off-bucket export/restore rehearsal and passphrase escrow; stack initialization;
actual PAT identity/expiry/scope and `/user/repos` creation; personal protection/
account-plan support and collaborator invitation; exact environment required
reviewer/`No restriction`/self-review/no-admin-bypass configuration; this workflow's tag rejection;
blocked unapproved run; current-branch
approval/preview and main approval/apply flows; CI tools on hosted runner; safe import/no-change preview
against real settings. No AWS OIDC or live provisioning is implemented. Never mark
these gates complete from offline tests or infer remote settings changes from docs.
This historical list predates the successful bootstrap, provider-only previews,
and reporter success recorded above; those successes do not prove current grants,
apply, invitee acceptance, recovery, or unrelated remote settings.
