# Verification record and limits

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
uses `up --yes --skip-preview`. Thus CI is an owner-approved update, **not a
preview/plan approval mechanism**. No privileges enter PR validation.

Protection semantics: Pulumi `protect` prevents deletion/replacement, not in-place
changes. Removing a declaration remains a protected deletion attempt until the
owner deliberately unprotects. Import is adoption with matching desired inputs,
not default-preserving discovery. See
https://www.pulumi.com/docs/iac/concepts/options/protect/ and
https://www.pulumi.com/docs/iac/concepts/options/import/ .

## Checks performed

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

## Actual offline engine smoke test (revision 3)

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

The script copies only the original provider-only `Pulumi.yaml` into a disposable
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
This proves root native YAML parsing/runtime/provider registration in preview;
it does **not** prove the disposable example, import behavior, remote APIs, S3,
actual token permissions, environment enforcement, or a live update. The smoke
script intentionally refuses adopted roots; this restriction is only for the
isolated smoke fixture, not for normal YAML validation/adoption.

## Not proven / must not be inferred

The pinned CLI/YAML runtime/provider were executed in a **network-isolated local
preview** as detailed below, not against S3 or GitHub. No authenticated GitHub
request, production storage provisioning, secret access, remote resource creation,
environment setting, commit or push occurred. Some exploratory upstream
source URLs returned 404; those were not used as evidence.

Storage-provider/account/bucket selection is still owner input: AWS is a provisional
implemented baseline, not a user-selected provider. Private repositories remain in
scope if the owner approves public inventory/log exposure; separate private
inventory is optional when confidentiality requires it.

Pending owner proof: chosen provider/bucket/prefix/IAM/version restore; nonempty passphrase
escrow and stack initialization; actual PAT identity/expiry/scope and `/user/repos`
creation; personal protection/account-plan support and collaborator invitation;
exact environment required reviewer/branch/no-tag/self-review settings; blocked
unapproved run; current-main approval/apply flow; CI tools on hosted runner; safe
import/no-change preview against real settings. Backend custom endpoints and OIDC
are explicitly not enabled. Never mark these gates complete from offline tests.
