# Verification evidence and limits

## Historical hosted evidence (before the portability refactor)

Run IDs identify immutable historical evidence without embedding deployment URLs:

- `49416590088`: approved empty-stack bootstrap.
- `49421916247` at `99e3c8c`: provider-only preview.
- `49447173213` at `5f1ff66`: redacted preview reporter and PR comment.
- `49454416483`: owner/provider apply; bot acceptance initially failed.
- `49465396296`: subsequent bot acceptance succeeded. Prior read-only observations
  reported push access without admin access; this is not new portability evidence.
- `49479131728`: package discovery exposed unsupported YAML aliases.
- `49497640599`: baseline native Repository adoption/import apply.

The alias defect was fixed using explicit option lists. Resource logical IDs,
actual names, merge flags, provider/version, protect and ignore semantics are
preserved by the portability change. A no-change live preview is expected from
that metadata-only substitution but **has not been run for this refactor**.

## Current local checks

The validator checks the checksum-pinned GitHub schema, native YAML input shapes,
protected explicit-provider resources and guarded workflow wiring. Runtime tests
cover canonical private backend handling, post-approval freshness, bot identity,
expiry, pagination-before-PATCH, error/count/token isolation, redaction/encoding,
PR freshness and JSON-stdin reporting. Synthetic alternate-owner tests use the
same strict configuration loader for routing and invitation eligibility, including
YAML-only inventory addition/removal and no-grants acceptance.
The generated `CODEOWNERS` mapping is checked against the YAML owner, with drift
rejected by validation. Local checks pass all 73 tests with both the current routing
and an alternate root apply branch/environment. Schema/workflow validation, actionlint,
shell syntax checks and whitespace checks pass. Credential-free pinned CLI package
discovery also accepted the scalar-variable program without a backend login or
resource execution. No hosted portability result is claimed here.

These checks do not invoke live GitHub/provider/backend APIs, initialize real
state, send invitations, or prove remote repository creation. Historical hosted
results do not substitute for a reviewed current preview. Interrupted-run lock
recovery and full owner-protection policy remain unresolved qualifications.
Environment reviewers, backend credential scope and branch protection must be
verified independently by the operator. Keep all private backend/state values
out of public evidence.
