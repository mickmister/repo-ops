#!/usr/bin/env python3
"""Separate, bounded invitee acceptance pass; no Pulumi or owner credentials."""
import json
import os
import sys
import urllib.request

import preflight
import deployment

API = "https://api.github.com"
MAX_PAGES = 10
PAGE_SIZE = 100
MAX_BODY = 2 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(token, method, url, expected=200):
    # All callers construct fixed API paths; never use response hrefs or Link URLs.
    if not url.startswith(API + "/"):
        raise ValueError("Rejected endpoint")
    req = urllib.request.Request(url, method=method, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=20) as response:
        if response.status != expected:
            raise ValueError("Unexpected status")
        if expected == 204:
            return None  # Successful empty PATCH response is not JSON.
        body = response.read(MAX_BODY + 1)
        if len(body) > MAX_BODY:
            raise ValueError("Response too large")
        return json.loads(body)


def approved(invitation):
    config = deployment.current()
    if not isinstance(invitation, dict):
        return False
    repo = invitation.get("repository")
    if not isinstance(repo, dict) or repo.get("full_name") not in config.grants:
        return False
    owner = repo.get("owner")
    inviter = invitation.get("inviter")
    invitee = invitation.get("invitee")
    return (
        isinstance(owner, dict) and owner.get("login") == config.owner and
        isinstance(inviter, dict) and inviter.get("login") == config.owner and
        isinstance(invitee, dict) and invitee.get("login") == config.bot and
        # The open-invitations list may omit this optional field.
        invitation.get("expired", False) is False and
        invitation.get("permissions") == "write" and
        type(invitation.get("id")) is int and invitation["id"] > 0
    )


def pending(token, api):
    invitations = []
    for page in range(1, MAX_PAGES + 1):
        data = api(token, "GET", API +
                   f"/user/repository_invitations?per_page={PAGE_SIZE}&page={page}")
        if not isinstance(data, list) or len(data) > PAGE_SIZE:
            raise ValueError("Malformed list")
        invitations.extend(item for item in data if approved(item))
        if len(data) < PAGE_SIZE:
            # Validate the complete bounded list before any remote mutation.
            ids = [item["id"] for item in invitations]
            if len(ids) != len(set(ids)):
                raise ValueError("Duplicate invitation")
            return invitations
    raise ValueError("Pagination limit")


def accept(env, api=request):
    stage = "identity-head"
    accepted = 0
    try:
        config = deployment.current()
        if not config.grants:
            print("No configured bot grants. No invitation API operation.")
            return 0
        # Reuse identity/current exact head checks, NOT storage/owner preflight.
        preflight.check_head(
            env, lambda url: api(env["GH_READ_TOKEN"], "GET", url),
            validate_inputs=preflight.check_identity)
        token = preflight.require(env, "AGENT_GITHUB_PAT")
        stage = "bot-auth"
        user = api(token, "GET", API + "/user")
        if (not isinstance(user, dict) or user.get("login") != config.bot or
                type(user.get("id")) is not int or user["id"] != config.bot_id):
            raise ValueError("Rejected authenticated account")
        stage = "list"
        invitations = pending(token, api)
        stage = "accept"
        for invitation in invitations:
            # Fail closed on ALL errors, including a 404 disappearance race.
            # Only an actual 204 may increment the accepted count.
            api(token, "PATCH", API + f"/user/repository_invitations/{invitation['id']}", 204)
            accepted += 1
    except Exception:
        print(f"Invitation acceptance failed at {stage}; accepted={accepted}. "
              "Any successful apply is unchanged.", file=sys.stderr)
        return 1
    print(f"Invitation acceptance completed; matched={len(invitations)}; accepted={accepted}.")
    return 0


def main():
    return accept(os.environ)


if __name__ == "__main__":
    sys.exit(main())
