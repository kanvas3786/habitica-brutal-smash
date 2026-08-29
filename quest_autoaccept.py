#!/usr/bin/env python3
"""Automatically accept pending Habitica party quest invitations, checked every 15 minutes via cron."""

import os
import sys
import argparse
from datetime import datetime

import requests

API_BASE = "https://habitica.com/api/v3"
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


def fetch_party(headers: dict) -> dict | None:
    """Return the user's party group object, or None if not in a party."""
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

    try:
        party = fetch_party(headers)
    except requests.RequestException as e:
        log(f"SKIP: could not reach Habitica API to fetch party ({e}).")
        return 0

    if party is None:
        log("SUMMARY: not in a party — nothing to do.")
        return 0

    quest = party.get("quest") or {}
    rsvp_needed = bool(quest.get("RSVPNeeded"))
    quest_key = quest.get("key")
    group_id = party.get("_id")

    if not rsvp_needed:
        log("SUMMARY: no pending quest invite.")
        return 0

    if args.dry_run:
        log(f"DRY RUN: pending invite for quest '{quest_key}' in party {group_id} — would accept.")
        return 0

    try:
        accept_quest(headers, group_id)
    except RuntimeError as e:
        log(f"SUMMARY: failed to accept quest '{quest_key}' — {e}.")
        return 0
    except requests.RequestException as e:
        log(f"SUMMARY: network error while accepting quest '{quest_key}' ({e}).")
        return 0

    log(f"SUMMARY: accepted quest invite '{quest_key}' in party {group_id}.")
    return 0


if __name__ == "__main__":
    assert API_BASE == "https://habitica.com/api/v3", "unexpected API base URL"
    sys.exit(main())
