"""Issue alerts: one issue when a vendor breaks, closed when it recovers. No real GitHub calls."""

import json

import httpx

from subprocessor_watch import alerts
from subprocessor_watch.alerts import GitHub, MARKER, open_alerts, plan

TODAY = "2026-12-20"


def state(vid, status="ok", since=None, detail=None):
    return {"vendor_id": vid, "name": vid.title(), "source": f"https://{vid}.example/subprocessors",
            "status": status, "status_detail": detail, "failing_since": since, "last_changed": "2026-12-19"}


def bot_issue(vid, number, login=alerts.BOT_LOGIN, **extra):
    return {"number": number, "user": {"login": login}, "body": f"{MARKER.format(vid)}\ntext", **extra}


def test_parse_error_opens_one_issue_with_plain_text():
    acts = plan([state("figma", "parse_error", TODAY, "no table matching 'AI Service Providers'")],
                {"figma"}, [], TODAY)
    assert [a["action"] for a in acts] == ["open"]
    assert "Figma" in acts[0]["title"] and "parse error" in acts[0]["title"]
    assert MARKER.format("figma") in acts[0]["body"]
    assert "last good list" in acts[0]["body"] and "AI Service Providers" in acts[0]["body"]


def test_already_reported_vendor_makes_no_noise():
    assert plan([state("figma", "parse_error", "2026-12-02")], {"figma"}, [bot_issue("figma", 7)], TODAY) == []


def test_short_fetch_error_does_not_open_an_issue():
    # A site down for a day keeps its last list and shows on the page; same rule as before.
    assert plan([state("zoom", "fetch_error", "2026-12-19")], {"zoom"}, [], TODAY) == []
    assert plan([state("zoom", "fetch_error", "2026-12-17")], {"zoom"}, [], TODAY)[0]["action"] == "open"


def test_recovered_vendor_closes_its_issue():
    acts = plan([state("atlassian")], {"atlassian"}, [bot_issue("atlassian", 3)], TODAY)
    assert acts == [{"action": "close", "vendor_id": "atlassian", "number": 3,
                     "comment": "Atlassian reads correctly again (2026-12-19). Closing."}]


def test_still_broken_but_now_fetch_error_stays_open():
    assert plan([state("figma", "fetch_error", TODAY)], {"figma"}, [bot_issue("figma", 7)], TODAY) == []


def test_unwatched_vendor_issue_is_closed():
    acts = plan([], set(), [bot_issue("openai", 9)], TODAY)
    assert acts[0]["action"] == "close" and "no longer watched" in acts[0]["comment"]


def test_only_bot_issues_count():
    # Someone copying the marker into their own issue (or a PR) can't make the bot close or skip anything.
    fake = bot_issue("atlassian", 4, login="someone")
    pr = bot_issue("atlassian", 5, pull_request={"url": "x"})
    assert open_alerts([fake, pr]) == {}
    assert plan([state("atlassian")], {"atlassian"}, [fake, pr], TODAY) == []


def test_detail_cannot_break_out_of_the_code_block():
    acts = plan([state("x", "parse_error", TODAY, "```\n@everyone")], {"x"}, [], TODAY)
    assert acts[0]["body"].count("```") == 2


def test_main_calls_github_api(tmp_path, monkeypatch):
    data = tmp_path / "data" / "vendors"
    data.mkdir(parents=True)
    (data / "figma.json").write_text(json.dumps(state("figma", "parse_error", TODAY, "layout")))
    (data / "atlassian.json").write_text(json.dumps(state("atlassian")))
    monkeypatch.setattr(alerts, "ROOT", tmp_path)
    monkeypatch.setattr(alerts, "load_config", lambda: ([{"vendor_id": "figma"}, {"vendor_id": "atlassian"}], {}))

    calls = []

    def handler(req: httpx.Request):
        calls.append((req.method, req.url.path, json.loads(req.content) if req.content else None))
        if req.method == "GET":
            return httpx.Response(200, json=[bot_issue("atlassian", 3)])
        return httpx.Response(201 if req.method == "POST" else 200, json={})

    gh = GitHub("owner/repo", "t", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert alerts.main(["--date", TODAY], gh=gh) == 0
    methods = [(m, p) for m, p, _ in calls]
    assert ("POST", "/repos/owner/repo/issues") in methods                 # open figma
    assert ("POST", "/repos/owner/repo/issues/3/comments") in methods      # comment on atlassian
    assert ("PATCH", "/repos/owner/repo/issues/3") in methods              # close atlassian
    assert [b for m, p, b in calls if m == "PATCH"] == [{"state": "closed"}]


def test_dry_run_changes_nothing(tmp_path, monkeypatch):
    data = tmp_path / "data" / "vendors"
    data.mkdir(parents=True)
    (data / "figma.json").write_text(json.dumps(state("figma", "parse_error", TODAY)))
    monkeypatch.setattr(alerts, "ROOT", tmp_path)
    monkeypatch.setattr(alerts, "load_config", lambda: ([{"vendor_id": "figma"}], {}))
    methods = []

    def handler(req):
        methods.append(req.method)
        return httpx.Response(200, json=[])

    gh = GitHub("owner/repo", None, client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert alerts.main(["--dry-run", "--date", TODAY], gh=gh) == 0
    assert methods == ["GET"]
