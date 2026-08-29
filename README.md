# habitica-brutal-smash

Automatically casts the Habitica warrior skill "Brutal Smash" every day at 7am — as many times as your mana allows in that one run.

Brutal Smash costs 10 mana, requires the `warrior` class, and targets a task (habit/daily/todo) — it makes that task more blue/less red, and additionally deals bonus damage to your party's boss if a boss quest happens to be active. The script auto-picks the first incomplete task each run and casts on it repeatedly, draining mana down below 10, then stops until the next day.

## 1. Get your Habitica credentials

Go to https://habitica.com/user/settings/api and copy your **User ID** and **API Token**.

## 2. Export them for manual/interactive use

Add these lines to `~/.bashrc` (replace with your real values), then run `source ~/.bashrc`:

```bash
export HABITICA_USER_ID="your-user-id-here"
export HABITICA_API_TOKEN="your-api-token-here"
```

## 3. Try a dry run

This checks your class and mana and reports how many casts *would* happen, without actually casting anything:

```bash
python3 brutal_smash.py --dry-run
```

## 4. Schedule it with cron

Cron jobs don't read `~/.bashrc`, so the credentials need to be set directly in your crontab too. Run:

```bash
crontab -e
```

And add (replacing the placeholders with your real values):

```
HABITICA_USER_ID=your-user-id-here
HABITICA_API_TOKEN=your-api-token-here
0 7 * * * /usr/bin/python3 /home/avnee/habitica-brutal-smash/brutal_smash.py >> /home/avnee/habitica-brutal-smash/run.log 2>&1
*/15 * * * * /usr/bin/python3 /home/avnee/habitica-brutal-smash/quest_autoaccept.py >> /home/avnee/habitica-brutal-smash/quest_autoaccept.log 2>&1
```

The credential lines only need to be set once — they apply to every job listed below them, including `quest_autoaccept.py` (see below).

Save and exit. Check it's registered with `crontab -l`.

## 5. Check the log

Every run appends a summary line to `run.log`, e.g.:

```
[2026-08-30 07:00:01] SUMMARY: cast Brutal Smash 4 time(s) this run. Remaining mp: 3.0. Stopped because: mp below 10.
```

If conditions aren't met (wrong class, no incomplete task to target, API error), it logs why and does nothing else — no alerts, just a log line.

## Auto-accepting party quest invites

`quest_autoaccept.py` checks every 15 minutes whether your Habitica party has a pending quest invite (`RSVPNeeded`) and accepts it automatically, so quests start promptly even if no one's around to click Accept.

It uses the same `HABITICA_USER_ID`/`HABITICA_API_TOKEN` credentials as `brutal_smash.py` above — no separate setup needed.

Try a dry run first (reports whether an invite is pending, without accepting):

```bash
python3 quest_autoaccept.py --dry-run
```

Its crontab line is already included in step 4 above. Check `quest_autoaccept.log` for a summary line each run, e.g.:

```
[2026-08-29 13:15:01] SUMMARY: no pending quest invite.
```

## Requirements

- Python 3 with the `requests` library (already available; no virtualenv needed on this machine).
