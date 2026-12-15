import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, Mock, patch
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import accept_invitations as invites
import validate


def invitation(id=1, **changes):
    return dict(id=id, repository={"full_name": "mickmister/gh-agentic-workflows",
                                  "owner": {"login": "mickmister"}},
                inviter={"login": "mickmister"}, invitee={"login": invites.BOT},
                permissions="write", **changes)


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.env = dict(GITHUB_REPOSITORY="mickmister/repo-ops", GITHUB_REPOSITORY_OWNER="mickmister",
                        GITHUB_REF="refs/heads/topic/deep", EVENT_DELETED="false", GITHUB_EVENT_NAME="push",
                        GITHUB_API_URL=invites.API, GITHUB_SHA="a" * 40,
                        GH_READ_TOKEN="read-secret", AGENT_GITHUB_PAT="bot-secret")
        self.items = [invitation()]
        self.calls = []
        self.user = {"login": invites.BOT, "id": invites.BOT_ID}

    def api(self, token, method, url, expected=200):
        self.calls.append((token, method, url, expected))
        if "/git/ref/" in url:
            self.assertEqual(token, "read-secret")
            return {"ref": self.env["GITHUB_REF"], "object": {"type": "commit", "sha": self.env["GITHUB_SHA"]}}
        self.assertEqual(token, "bot-secret")
        if url == invites.API + "/user":
            return self.user
        if method == "PATCH":
            self.assertEqual(expected, 204)
            id = int(url.rsplit("/", 1)[1])
            self.items = [item for item in self.items if item.get("id") != id]
            return None
        page = int(url.rsplit("=", 1)[1])
        return self.items[(page - 1) * 100:page * 100]

    def invoke(self, api=None):
        self.log = io.StringIO()
        with contextlib.redirect_stdout(self.log), contextlib.redirect_stderr(self.log):
            return invites.accept(self.env, api or self.api)

    def test_success_204_twice_noop_exact_paths_and_token_isolation(self):
        self.assertEqual(self.invoke(), 0)
        self.assertEqual([c[2:] for c in self.calls], [
            (invites.API + "/repos/mickmister/repo-ops/git/ref/heads/topic/deep", 200),
            (invites.API + "/user", 200),
            (invites.API + "/user/repository_invitations?per_page=100&page=1", 200),
            (invites.API + "/user/repository_invitations/1", 204)])
        self.assertIn("accepted=1", self.log.getvalue())
        self.calls = []
        self.env.update(GITHUB_EVENT_NAME="workflow_dispatch", EVENT_DELETED="null")
        self.assertEqual(self.invoke(), 0)
        self.assertIn("matched=0; accepted=0", self.log.getvalue())
        self.assertFalse(any(c[1] == "PATCH" for c in self.calls))

    def test_identity_and_head_before_bot_or_mutation(self):
        original = self.env.copy()
        for key, value in (("GITHUB_REPOSITORY", "other/repo"), ("GITHUB_REPOSITORY_OWNER", "other"),
                           ("GITHUB_EVENT_NAME", "pull_request"), ("GITHUB_REF", "refs/tags/v1"),
                           ("EVENT_DELETED", "true"), ("GITHUB_API_URL", "https://evil.invalid"),
                           ("GH_READ_TOKEN", ""), ("GITHUB_SHA", "bad")):
            self.env = dict(original, **{key: value})
            api = Mock()
            with self.subTest(key=key):
                self.assertEqual(self.invoke(api), 1)
                api.assert_not_called()
        self.env = original
        for result in ({}, {"ref": self.env["GITHUB_REF"], "object": {"type": "commit", "sha": "b" * 40}}):
            api = Mock(return_value=result)
            self.assertEqual(self.invoke(api), 1)
            self.assertEqual(api.call_count, 1)

    def test_optional_expired_field_in_open_list(self):
        # GitHub's repository-invitation-items example omits expired entirely.
        for fields, accepted in (({}, True), ({"expired": False}, True),
                                 ({"expired": True}, False), ({"expired": None}, False),
                                 ({"expired": "false"}, False), ({"expired": 0}, False)):
            with self.subTest(fields=fields):
                self.items = [invitation(**fields)]
                self.calls = []
                self.assertEqual(self.invoke(), 0)
                self.assertEqual(len([c for c in self.calls if c[1] == "PATCH"]), int(accepted))
                self.assertEqual(len(self.items), 0 if accepted else 1)
                self.assertIn(f"accepted={int(accepted)}", self.log.getvalue())

    def test_owner_or_wrong_bot_token_rejected(self):
        for user in (None, {}, {"login": "mickmister", "id": 1},
                     {"login": invites.BOT, "id": 1}, {"login": "other", "id": invites.BOT_ID}):
            self.user = user
            self.calls = []
            self.assertEqual(self.invoke(), 1)
            self.assertEqual(len(self.calls), 2)
            self.assertIn("bot-auth", self.log.getvalue())
        del self.env["AGENT_GITHUB_PAT"]
        self.env["GITHUB_TOKEN"] = "owner-secret"
        self.calls = []
        self.assertEqual(self.invoke(), 1)
        self.assertEqual(len(self.calls), 1)

    def test_filter_unrelated_null_malformed_expired_and_role(self):
        variants = [None, "private-inventory", {}, invitation()]
        for field in ("inviter", "invitee"):
            for value in (None, {}, "mickmister", {"login": "wrong"}):
                item = invitation()
                item[field] = value
                variants.append(item)
        for repo in (None, {}, {"full_name": "other/private"},
                     {"full_name": "mickmister/gh-agentic-workflows", "owner": None},
                     {"full_name": "mickmister/gh-agentic-workflows", "owner": {"login": "wrong"}}):
            item = invitation()
            item["repository"] = repo
            variants.append(item)
        for key, values in {"expired": [True, None, "false"], "permissions": ["push", "admin", None],
                            "id": [True, -1, 0, "1", None]}.items():
            for value in values:
                item = invitation()
                item[key] = value
                variants.append(item)
        self.assertEqual([item for item in variants if invites.approved(item)], [invitation()])
        self.items = [item for item in variants if isinstance(item, dict)]
        # Use distinct IDs so mock removal cannot conflate approved and rejected entries.
        for index, item in enumerate(self.items, 1):
            if invites.approved(item):
                item["id"] = 999
        self.assertEqual(self.invoke(), 0)
        self.assertEqual([c[2] for c in self.calls if c[1] == "PATCH"],
                         [invites.API + "/user/repository_invitations/999"])
        self.assertNotIn("private", self.log.getvalue())

    def test_full_paginated_lists_and_complete_before_patch(self):
        self.items = [{"id": i} for i in range(100)] + [invitation(101)]
        self.assertEqual(self.invoke(), 0)
        self.assertTrue(self.calls[3][2].endswith("page=2"))
        self.assertEqual(self.calls[4][1], "PATCH")
        self.items = [{"id": i} for i in range(100)]
        self.calls = []
        self.assertEqual(self.invoke(), 0)
        self.assertTrue(self.calls[-1][2].endswith("page=2"))

    def test_bounded_or_malformed_lists_fail_before_mutation(self):
        for response in ({}, None, [invitation()] * 2, [{}] * 101, [{}] * 100):
            def api(token, method, url, expected=200):
                if "repository_invitations?" in url:
                    self.calls.append((token, method, url, expected))
                    return response
                return self.api(token, method, url, expected)
            self.calls = []
            self.assertEqual(self.invoke(api), 1)
            self.assertFalse(any(c[1] == "PATCH" for c in self.calls))
            self.assertLessEqual(len(self.calls), invites.MAX_PAGES + 2)

    def test_auth_list_patch_errors_are_failures_and_secret_free(self):
        for target in ("/user", "?per_page=100&page=1", "/repository_invitations/1"):
            for code in (302, 304, 401, 403, 404, 409, 451, 500):
                def api(token, method, url, expected=200):
                    if url.endswith(target):
                        raise HTTPError(url, code, "bot-secret read-secret private-inventory", {}, None)
                    return self.api(token, method, url, expected)
                with self.subTest(target=target, code=code):
                    self.assertEqual(self.invoke(api), 1)
                    self.assertIn("accepted=0", self.log.getvalue())
                    for private in ("bot-secret", "read-secret", "private-inventory", "https://"):
                        self.assertNotIn(private, self.log.getvalue())

    def test_partial_acceptance_retains_success_count_and_retry_is_noop_for_completed(self):
        self.items = [invitation(1), invitation(2)]
        self.items[1]["repository"]["full_name"] = "mickmister/github-ultimate"
        def api(token, method, url, expected=200):
            if method == "PATCH" and url.endswith("/2"):
                raise HTTPError(url, 404, "private disappearance race", {}, None)
            return self.api(token, method, url, expected)
        self.assertEqual(self.invoke(api), 1)
        self.assertIn("failed at accept; accepted=1", self.log.getvalue())
        self.assertEqual([item["id"] for item in self.items], [2])
        self.calls = []
        self.assertEqual(self.invoke(), 0)
        self.assertEqual([c[2] for c in self.calls if c[1] == "PATCH"],
                         [invites.API + "/user/repository_invitations/2"])

    def test_head_read_failure_never_reaches_invitation_endpoints(self):
        api = Mock(side_effect=RuntimeError("read-secret private-head-error"))
        self.assertEqual(self.invoke(api), 1)
        self.assertEqual(api.call_count, 1)
        self.assertIn("identity-head", self.log.getvalue())
        self.assertNotIn("private-head-error", self.log.getvalue())
        self.assertNotIn("read-secret", self.log.getvalue())

    def test_transport_no_redirect_version_empty_204_and_json(self):
        response = MagicMock()
        response.__enter__.return_value.status = 204
        opener = Mock()
        opener.open.return_value = response
        with patch.object(invites.urllib.request, "build_opener", return_value=opener) as build:
            url = invites.API + "/user/repository_invitations/1"
            self.assertIsNone(invites.request("secret", "PATCH", url, 204))
            response.__enter__.return_value.read.assert_not_called()
            self.assertIsInstance(build.call_args.args[0], invites.NoRedirect)
            req = opener.open.call_args.args[0]
            self.assertEqual(req.full_url, url)
            self.assertEqual(req.method, "PATCH")
            self.assertEqual(req.get_header("Authorization"), "Bearer secret")
            self.assertEqual(req.get_header("X-github-api-version"), "2022-11-28")
            response.__enter__.return_value.status = 200
            response.__enter__.return_value.read.return_value = b'[]'
            self.assertEqual(invites.request("secret", "GET", invites.API + "/user"), [])
            for code in (301, 302, 307, 308):
                self.assertIsNone(invites.NoRedirect().redirect_request(req, None, code, "", {}, "https://evil.invalid"))
            for status in (204, 304, 302):
                response.__enter__.return_value.status = status
                with self.assertRaises(ValueError):
                    invites.request("secret", "GET", invites.API + "/user")
            with self.assertRaises(ValueError):
                invites.request("secret", "GET", "https://api.github.com.evil.invalid/user")


class StaticAcceptanceTests(unittest.TestCase):
    def assert_grants_match_allowlist(self, resources, allowlist):
        references = {"${" + key + ".name}": r["properties"]["name"]
                      for key, r in resources.items()
                      if r["type"] == "github:index/repository:Repository"}
        grants = [r["properties"] for r in resources.values()
                  if r["type"] == "github:index/repositoryCollaborator:RepositoryCollaborator"]
        self.assertEqual(len(grants), len(allowlist))
        self.assertEqual({"mickmister/" + references.get(r["repository"], r["repository"])
                          for r in grants}, allowlist)
        self.assertTrue(all(r["username"] == invites.BOT and r["permission"] == "push" for r in grants))

    def test_allowlist_matches_root_collaborator_declarations(self):
        resources = validate.load(ROOT / "Pulumi.yaml")["resources"]
        self.assert_grants_match_allowlist(resources, invites.ALLOWLIST)

    def test_new_repository_with_referenced_grant_and_literal_allowlist(self):
        doc = validate.load(ROOT / "Pulumi.yaml")
        doc["resources"].update(validate.load(ROOT / "examples/new-repository.yaml"))
        doc["resources"]["newRepositoryExampleAgent"] = {
            "type": "github:index/repositoryCollaborator:RepositoryCollaborator",
            "properties": {"repository": "${newRepositoryExample.name}",
                           "username": invites.BOT, "permission": "push"},
            "options": {"provider": "${github}", "protect": "true"},
        }
        schema = json.loads((ROOT / ".cache/github-schema.json").read_text())
        validate.project(doc, schema)
        allowlist = invites.ALLOWLIST | {"mickmister/replace-with-new-repository-name"}
        self.assert_grants_match_allowlist(doc["resources"], allowlist)
        with self.assertRaises(AssertionError):
            self.assert_grants_match_allowlist(doc["resources"], invites.ALLOWLIST)
        doc["resources"]["newRepositoryExampleAgent"]["properties"]["repository"] = "${missingRepository.name}"
        with self.assertRaises(AssertionError):
            self.assert_grants_match_allowlist(doc["resources"], allowlist)

    def test_workflow_mutations(self):
        original = validate.load(ROOT / ".github/workflows/apply.yml")
        validate.workflow(original)
        mutations = [
            lambda d: d["jobs"]["apply"]["steps"][4].update({"if": "always()"}),
            lambda d: d["jobs"]["apply"]["steps"][4].update({"if": "failure()"}),
            # A successful preview must never run acceptance or receive the bot PAT.
            lambda d: d["jobs"]["apply"]["steps"][4].update({
                "if": "${{ success() && steps.pulumi.outcome == 'success' }}"}),
            lambda d: d["jobs"]["apply"]["steps"][4].pop("if"),
            lambda d: d["jobs"]["apply"]["steps"][4].update({"continue-on-error": "true"}),
            lambda d: d["jobs"]["apply"].update(env={"GITHUB_TOKEN": "owner"}),
            lambda d: d.update(env={"PULUMI_BACKEND_URL": "storage"}),
            lambda d: d["jobs"]["apply"]["steps"].append({"run": "pulumi up"}),
        ]
        for key in ("REPO_OPS_PAT", "GITHUB_TOKEN", "PULUMI_BACKEND_URL", "AWS_SECRET_ACCESS_KEY", "PULUMI_CONFIG_PASSPHRASE"):
            mutations.append(lambda d, key=key: d["jobs"]["apply"]["steps"][4]["env"].update({key: "forbidden"}))
        for key in original["jobs"]["apply"]["steps"][4]["env"]:
            mutations.append(lambda d, key=key: d["jobs"]["apply"]["steps"][4]["env"].update({key: "wrong"}))
        for mutation in mutations:
            doc = copy.deepcopy(original)
            mutation(doc)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate.workflow(doc)


if __name__ == "__main__":
    unittest.main()
