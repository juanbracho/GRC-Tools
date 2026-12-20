"""Open a GitHub issue the first day a vendor needs a person, close it when it recovers.

Usage (in the GitHub Action, after the day's data is pushed):
``python -m subprocessor_watch.alerts``  (needs GITHUB_TOKEN and GITHUB_REPOSITORY)
``python -m subprocessor_watch.alerts --dry-run``  prints what it would do, needs no token for planning

Why: a broken vendor used to turn every daily run red until someone fixed it, so after
a few days the red mark stopped meaning anything. Now each problem gets one issue (one
email), the run stays green, and red is kept for the tool itself breaking.

The bot only touches issues it opened itself: each carries a hidden marker with the
vendor_id, and issues by anyone else are ignored even if they copy the marker.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

import httpx

from .__main__ import ROOT, load_config, needs_attention

BOT_LOGIN = "github-actions[bot]"
MARKER = "<!-- subprocessor-watch:vendor={} -->"
_MARKER_RE = re.compile(r"<!-- subprocessor-watch:vendor=([a-z0-9-]+) -->")
API = "https://api.github.com"

_WHY = {
    "parse_error": "The page loaded, but its layout no longer matches what the reader expects "
                   "(usually a redesign). The reader needs updating.",
    "fetch_error": "The page could not be loaded for several days in a row "
                   "(blocked, moved or down).",
}


def open_alerts(issues: list[dict]) -> dict[str, dict]:
    """vendor_id -> open issue, for issues this bot opened (pull requests and other authors ignored)."""
    found = {}
    for issue in issues:
        if "pull_request" in issue or (issue.get("user") or {}).get("login") != BOT_LOGIN:
            continue
        m = _MARKER_RE.search(issue.get("body") or "")
        if m:
            found.setdefault(m.group(1), issue)
    return found


def issue_text(state: dict) -> tuple[str, str]:
    title = f"Subprocessor Watch: can't read {state['name']} ({state['status'].replace('_', ' ')})"
    body = "\n".join([
        MARKER.format(state["vendor_id"]),
        f"**{state['name']}** needs a look. {_WHY.get(state['status'], '')}",
        "",
        f"- Failing since: {state.get('failing_since') or 'unknown'}",
        f"- Page: {state['source']}",
        "- Detail:",
        "",
        "```",
        (state.get("status_detail") or "none").replace("```", "'''"),
        "```",
        "",
        "Nothing is lost meanwhile: the page keeps showing this vendor's last good list.",
        "To fix: compare the live page with the vendor's entry in `vendors.yaml`, update it, "
        "then run the tests and `python -m subprocessor_watch.spotcheck --vendor "
        f"{state['vendor_id']}`.",
        "",
        "This issue was opened automatically and closes itself once the vendor reads correctly again.",
    ])
    return title, body


def plan(states: list[dict], watched: set[str], issues: list[dict], today: str) -> list[dict]:
    """What to do today. Pure function, so it can be tested without GitHub.
    - open: the vendor needs a person (same rule as the old red run) and has no open alert;
    - close: an open alert whose vendor reads fine again, or is no longer watched;
    - anything else (still broken, already reported): do nothing, so no daily noise."""
    alerts = open_alerts(issues)
    by_id = {s["vendor_id"]: s for s in states}
    actions = []
    for vid in sorted(watched):
        s = by_id.get(vid)
        if s and vid not in alerts and needs_attention([s], today):
            title, body = issue_text(s)
            actions.append({"action": "open", "vendor_id": vid, "title": title, "body": body})
    for vid, issue in sorted(alerts.items()):
        s = by_id.get(vid)
        if vid not in watched or s is None:
            comment = "This vendor is no longer watched. Closing."
        elif s["status"] == "ok":
            comment = f"{s['name']} reads correctly again ({s['last_changed'] or today}). Closing."
        else:
            continue
        actions.append({"action": "close", "vendor_id": vid, "number": issue["number"], "comment": comment})
    return actions


class GitHub:
    def __init__(self, repo: str, token: str | None, client: httpx.Client | None = None):
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.base = f"{API}/repos/{repo}"
        self.client = client or httpx.Client(headers=headers, timeout=30)

    def open_issues(self) -> list[dict]:
        issues, page = [], 1
        while True:
            r = self.client.get(f"{self.base}/issues", params={"state": "open", "per_page": 100, "page": page})
            r.raise_for_status()
            batch = r.json()
            issues += batch
            if len(batch) < 100:
                return issues
            page += 1

    def apply(self, a: dict) -> None:
        if a["action"] == "open":
            r = self.client.post(f"{self.base}/issues", json={"title": a["title"], "body": a["body"]})
            r.raise_for_status()
        else:
            r = self.client.post(f"{self.base}/issues/{a['number']}/comments", json={"body": a["comment"]})
            r.raise_for_status()
            r = self.client.patch(f"{self.base}/issues/{a['number']}", json={"state": "closed"})
            r.raise_for_status()


def load_states(data_dir: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((data_dir / "vendors").glob("*.json"))]


def main(argv=None, gh: GitHub | None = None) -> int:
    import datetime as dt
    p = argparse.ArgumentParser(description="Open/close GitHub issues for vendors that need a person.")
    p.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    p.add_argument("--date", default=dt.datetime.now(dt.UTC).date().isoformat(), help="override today (UTC)")
    args = p.parse_args(argv)

    repo = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GITHUB_TOKEN")
    if gh is None:
        if not repo or (not token and not args.dry_run):
            print("GITHUB_REPOSITORY and GITHUB_TOKEN are required (or use --dry-run).", file=sys.stderr)
            return 2
        gh = GitHub(repo, token)

    vendors, _ = load_config()
    watched = {v["vendor_id"] for v in vendors if not v.get("manual")}
    actions = plan(load_states(ROOT / "data"), watched, gh.open_issues(), args.date)
    if not actions:
        print("alerts: nothing to open or close")
    for a in actions:
        print(f"alerts: {a['action']} {a['vendor_id']}" + (f" (#{a['number']})" if "number" in a else ""))
        if not args.dry_run:
            gh.apply(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
