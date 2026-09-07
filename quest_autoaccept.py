#!/usr/bin/env python3
"""Automatically accept pending Habitica party quest invitations, checked every 5 minutes via cron."""

import json
import os
import sys
import argparse
from datetime import datetime

import requests

API_BASE = "https://habitica.com/api/v3"
USER_ENDPOINT = f"{API_BASE}/user"
PARTY_ENDPOINT = f"{API_BASE}/groups/party"
QUEST_ACCEPT_ENDPOINT_TMPL = f"{API_BASE}/groups/{{group_id}}/quests/accept"
TIMEOUT = 10  # seconds


def log(msg: str) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def get_headers() -> dict:
    user_id = os.environ.get("HABITICA_USER_ID")
    api_token = os.environ.get("HABITICA_API_TOKEN")
    if not user_id or not api_token:
        log("ERROR: HABITICA_USER_ID and/or HABITICA_API_TOKEN not set in environment.")
        sys.exit(1)
    return {
        "x-api-user": user_id,
        "x-api-key": api_token,
        "x-client": f"{user_id}-QuestAutoAcceptScript",
    }


def fetch_user_party(headers: dict) -> dict:
    """Return the current user's own `party` sub-document from /api/v3/user.

    This is the only place Habitica exposes `quest.RSVPNeeded` — the
    /groups/party endpoint's quest object does NOT carry that field, it only
    has key/active/leader/members/extra. Checking RSVPNeeded on the group
    endpoint (as this script used to) always evaluates false, even with a
    real pending invite, because the field simply isn't there.
    """
    resp = requests.get(USER_ENDPOINT, headers=headers, params={"userFields": "party"}, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json()["data"].get("party") or {}


def fetch_group_party(headers: dict) -> dict | None:
    """Return the party group object (for extra debug context), or None if not in a party."""
    resp = requests.get(PARTY_ENDPOINT, headers=headers, timeout=TIMEOUT)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()["data"]


def accept_quest(headers: dict, group_id: str) -> dict:
    resp = requests.post(
        QUEST_ACCEPT_ENDPOINT_TMPL.format(group_id=group_id),
        headers=headers,
        timeout=TIMEOUT,
    )
    if resp.status_code >= 400:
        try:
            message = resp.json().get("message", resp.text)
        except ValueError:
            message = resp.text
        raise RuntimeError(f"{resp.status_code}: {message}")
    return resp.json()


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto-accept pending Habitica party quest invites")
    parser.add_argument("--dry-run", action="store_true",
                         help="Check for a pending invite only; report it without accepting.")
    args = parser.parse_args()

    headers = get_headers()
    my_user_id = headers["x-api-user"]

    try:
        user_party = fetch_user_party(headers)
    except requests.RequestException as e:
        log(f"SKIP: could not reach Habitica API to fetch user party ({e}).")
        return 0

    log(f"DEBUG: user.party = {json.dumps(user_party)}")

    group_id = user_party.get("_id")
    if not group_id:
        log("SUMMARY: not in a party — nothing to do.")
        return 0

    quest = user_party.get("quest") or {}
    rsvp_needed = bool(quest.get("RSVPNeeded"))
    quest_key = quest.get("key")

    # Extra debug context from the group endpoint — not used for the
    # accept/skip decision (that field lives only on the user endpoint,
    # see fetch_user_party docstring), but useful to cross-check while
    # debugging, e.g. seeing every member's RSVP state.
    try:
        group_party = fetch_group_party(headers)
        if group_party is not None:
            group_quest = group_party.get("quest") or {}
            log(f"DEBUG: groups/party quest = {json.dumps(group_quest)}")
            members = group_quest.get("members") or {}
            log(f"DEBUG: my RSVP entry in group quest.members[{my_user_id}] = {members.get(my_user_id, '<missing>')}")
        else:
            log("DEBUG: groups/party returned 404 (not in a party) — inconsistent with user.party having an _id.")
    except requests.RequestException as e:
        log(f"DEBUG: could not fetch groups/party for extra context ({e}).")

    log(f"DEBUG: quest_key={quest_key!r} rsvp_needed={rsvp_needed} group_id={group_id!r}")

    if not rsvp_needed:
        log("SUMMARY: no pending quest invite.")
        return 0

    if args.dry_run:
        log(f"DRY RUN: pending invite for quest '{quest_key}' in party {group_id} — would accept.")
        return 0

    try:
        result = accept_quest(headers, group_id)
    except RuntimeError as e:
        log(f"SUMMARY: failed to accept quest '{quest_key}' — {e}.")
        return 0
    except requests.RequestException as e:
        log(f"SUMMARY: network error while accepting quest '{quest_key}' ({e}).")
        return 0

    log(f"DEBUG: accept response = {json.dumps(result)}")
    log(f"SUMMARY: accepted quest invite '{quest_key}' in party {group_id}.")
    return 0


if __name__ == "__main__":
    assert API_BASE == "https://habitica.com/api/v3", "unexpected API base URL"
    sys.exit(main())
