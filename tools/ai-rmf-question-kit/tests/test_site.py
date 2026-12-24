"""Page: content checks, escaping, security policy, CSV safety. No network."""

import base64
import copy
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from ai_rmf_question_kit import site

ROOT = Path(__file__).resolve().parent.parent
FRAMEWORK = json.loads((ROOT / "data" / "framework.json").read_text(encoding="utf-8"))
QUESTIONS = yaml.safe_load((ROOT / "questions.yaml").read_text(encoding="utf-8"))["questions"]
PAGE = site.render(FRAMEWORK, QUESTIONS)


def test_questions_are_complete_and_real():
    site.check_questions(QUESTIONS, FRAMEWORK)
    assert len(QUESTIONS) == 22
    fns = {FRAMEWORK["subcategories"][q["id"]]["function"] for q in QUESTIONS}
    assert fns == {"Govern", "Map", "Measure", "Manage"}


def test_bad_question_files_are_rejected():
    with pytest.raises(site.QuestionError):
        site.check_questions([{**QUESTIONS[0], "id": "GOVERN 9.9"}], FRAMEWORK)
    with pytest.raises(site.QuestionError):
        site.check_questions([{**QUESTIONS[0], "red_flag": " "}], FRAMEWORK)
    with pytest.raises(site.QuestionError):
        site.check_questions([QUESTIONS[0], QUESTIONS[0]], FRAMEWORK)


def test_every_card_is_in_the_html_without_javascript():
    for q in QUESTIONS:
        assert f'data-id="{q["id"]}"' in PAGE
    assert 'id="toolbar" class="toolbar" hidden' in PAGE        # worksheet tools appear only with JS


def test_text_is_escaped():
    evil = copy.deepcopy(QUESTIONS)
    evil[0]["question"] = '<script>alert(1)</script>'
    fw = copy.deepcopy(FRAMEWORK)
    fw["subcategories"][evil[0]["id"]]["v2"]["text"] = '<img src=x onerror=alert(1)>'
    page = site.render(fw, evil)
    assert "<script>alert(1)</script>" not in page and "&lt;script&gt;" in page
    assert "<img src=x" not in page
    data = re.search(r'<script type="application/json" id="kit-data">(.*?)</script>', page, re.S).group(1)
    assert "<" not in data                                          # JSON block can't close itself


def test_csp_allows_only_our_inline_style_and_script():
    csp = re.search(r'Content-Security-Policy" content="([^"]+)"', PAGE).group(1)
    h = lambda t: base64.b64encode(hashlib.sha256(t.encode()).digest()).decode()
    assert "default-src 'none'" in csp and "connect-src 'none'" in csp and "form-action 'none'" in csp
    style = re.search(r"<style>(.*?)</style>", PAGE, re.S).group(1)
    script = re.findall(r"<script>(.*?)</script>", PAGE, re.S)
    assert f"'sha256-{h(style)}'" in csp and len(script) == 1 and f"'sha256-{h(script[0])}'" in csp


def test_links_are_https_only():
    hrefs = re.findall(r'href="([^"]+)"', PAGE)
    assert hrefs and all(u.startswith("https://") for u in hrefs)
    with pytest.raises(ValueError):
        site.link("javascript:alert(1)", "x")


def test_script_never_builds_html_from_strings():
    js = site.JS
    for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "fetch("):
        assert bad not in js


def test_change_box_numbers_match_the_data():
    s = FRAMEWORK["change_summary"]
    assert f"{s['rewritten']} of 72 items have mostly new wording" in PAGE
    assert '"Fair – with Harmful Bias Managed" is now just "Fair"' in PAGE


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_csv_cells_cannot_become_formulas():
    fn = re.search(r"function csvCell\(v\) \{.*?\n  \}", site.JS, re.S).group(0)
    script = fn + """
const cases = ["=SUM(A1)", "+1", "-1", "@x", "\\tx", "plain", 'say "hi"', null];
console.log(JSON.stringify(cases.map(csvCell)));"""
    out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert out[:5] == ['"\'=SUM(A1)"', '"\'+1"', '"\'-1"', '"\'@x"', '"\'\tx"']
    assert out[5:] == ['"plain"', '"say ""hi"""', '""']
