#!/usr/bin/env python3
"""Cast Habitica's Brutal Smash warrior skill as many times as possible, once a day via cron."""

import os
import sys
import time
import argparse
from datetime import datetime

import requests

API_BASE = "https://habitica.com/api/v3"
CAST_ENDPOINT = f"{API_BASE}/user/class/cast/smash"
USER_ENDPOINT = f"{API_BASE}/user"
TASKS_ENDPOINT = f"{API_BASE}/tasks/user"
TIMEOUT = 10  # seconds
MANA_COST = 10
REQUIRED_CLASS = "warrior"
MAX_CASTS_PER_RUN = 50  # safety cap against runaway loops
SLEEP_BETWEEN_CASTS = 0.5  # seconds, be polite to the API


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
        "x-client": f"{user_id}-BrutalSmashScript",
    }


def fetch_user_stats(headers: dict) -> dict:
    resp = requests.get(USER_ENDPOINT, headers=headers, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json()["data"]["stats"]


def fetch_target_task_id(headers: dict) -> str | None:
    """Brutal Smash targets a task (habit/daily/todo). Pick the first incomplete one."""
    resp = requests.get(TASKS_ENDPOINT, headers=headers, timeout=TIMEOUT)
    resp.raise_for_status()
    for task in resp.json()["data"]:
        if task.get("type") in ("daily", "todo") and task.get("completed"):
            continue
        return task["_id"]
    return None


def cast_brutal_smash(headers: dict, target_id: str) -> dict:
    resp = requests.post(CAST_ENDPOINT, headers=headers, params={"targetId": target_id}, timeout=TIMEOUT)
    if resp.status_code >= 400:
        try:
            message = resp.json().get("message", resp.text)
        except ValueError:
            message = resp.text
        raise RuntimeError(f"{resp.status_code}: {message}")
    return resp.json()


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto-cast Habitica Brutal Smash repeatedly")
    parser.add_argument("--dry-run", action="store_true",
                         help="Check conditions only; report how many casts would happen without casting.")
    args = parser.parse_args()

    headers = get_headers()

    try:
        stats = fetch_user_stats(headers)
    except requests.RequestException as e:
        log(f"SKIP: could not reach Habitica API to fetch user stats ({e}).")
        return 0

    user_class = stats.get("class")
    mp = stats.get("mp", 0)

    if user_class != REQUIRED_CLASS:
        log(f"SKIP: user class is '{user_class}', not '{REQUIRED_CLASS}'.")
        return 0

    try:
        target_id = fetch_target_task_id(headers)
    except requests.RequestException as e:
        log(f"SKIP: could not reach Habitica API to fetch tasks ({e}).")
        return 0

    if target_id is None:
        log("SKIP: no incomplete task available to target.")
        return 0

    if args.dry_run:
        possible_casts = int(mp // MANA_COST)
        log(f"DRY RUN: class={user_class}, mp={mp:.1f}, target_task={target_id} — "
            f"would attempt up to {possible_casts} cast(s).")
        return 0

    casts = 0
    stop_reason = "unknown"

    while mp >= MANA_COST:
        if casts >= MAX_CASTS_PER_RUN:
            stop_reason = f"safety cap reached ({MAX_CASTS_PER_RUN} casts)"
            break

        try:
            result = cast_brutal_smash(headers, target_id)
        except RuntimeError as e:
            # Realistic 4xx cases: no active boss quest, quest boss died mid-loop,
            # insufficient mana (race condition since last check), wrong class, etc.
            stop_reason = f"cast rejected by API ({e})"
            break
        except requests.RequestException as e:
            stop_reason = f"network error while casting ({e})"
            break

        casts += 1
        data = result.get("data", {})
        new_stats = data.get("stats", {}) if isinstance(data.get("stats"), dict) else {}
        mp = new_stats.get("mp", mp - MANA_COST)
        time.sleep(SLEEP_BETWEEN_CASTS)
    else:
        stop_reason = f"mp below {MANA_COST}"

    log(f"SUMMARY: cast Brutal Smash {casts} time(s) this run. "
        f"Remaining mp: {mp:.1f}. Stopped because: {stop_reason}.")
    return 0


if __name__ == "__main__":
    assert MANA_COST == 10, "Brutal Smash costs 10 mana per Habitica API docs"
    assert REQUIRED_CLASS == "warrior", "Brutal Smash is a warrior-only skill"
    sys.exit(main())
