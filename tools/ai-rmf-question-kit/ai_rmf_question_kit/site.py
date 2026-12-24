"""Render site/index.html from data/framework.json (NIST's text) and questions.yaml (our wording).

One static file. Everything a reader needs is in the HTML, so the page works without JavaScript;
app.js only adds the worksheet (owner, status, notes, CSV). Safety: all text is escaped, links are
https only, and the Content-Security-Policy allows only this page's own stylesheet and script
(by hash) and no network requests at all.
"""

import base64
import hashlib
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent

FUNCTION_INTRO = {
    "Govern": "Rules, roles and accountability: who decides, and what the company has committed to.",
    "Map": "Context: what each AI use is for, what it touches, and what could go wrong.",
    "Measure": "Testing and tracking: checking that the AI works, stays safe and treats people fairly.",
    "Manage": "Acting on it: decisions about risk, switching things off, vendors and incidents.",
}
LEVEL_LABEL = {"same": "unchanged apart from the rename", "minor": "minor edits",
               "reworded": "reworded", "rewritten": "mostly new wording"}
REQUIRED = ("id", "question", "why", "owner", "evidence", "red_flag")
REPO = "https://github.com/juanbracho/GRC-Tools"


class QuestionError(Exception):
    pass


def _sha256(text: str) -> str:
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


CSS = (HERE / "style.css").read_text(encoding="utf-8")
JS = (HERE / "app.js").read_text(encoding="utf-8")


def e(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def link(url: str, text: str) -> str:
    if not url.startswith("https://"):
        raise ValueError(f"only https links are allowed: {url!r}")
    return f'<a href="{e(url)}">{e(text)}</a>'


def _json_for_html(obj) -> str:
    """JSON that can't close its <script> block or open a comment."""
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
            .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


def check_questions(questions: list[dict], framework: dict) -> None:
    seen = set()
    for q in questions:
        missing = [k for k in REQUIRED if not str(q.get(k) or "").strip()]
        if missing:
            raise QuestionError(f"{q.get('id')}: missing {missing}")
        if q["id"] not in framework["subcategories"]:
            raise QuestionError(f"{q['id']}: not a NIST AI RMF subcategory")
        if q["id"] in seen:
            raise QuestionError(f"{q['id']}: listed twice")
        seen.add(q["id"])


def _diff(ops: list) -> str:
    out, prev = "", ""
    for op, text in ops:
        t = e(text)
        if out and not (text[:1] in ",.;:)" or prev.endswith("(")):
            out += " "
        out += t if op == "=" else f"<del>{t}</del>" if op == "-" else f"<ins>{t}</ins>"
        prev = text
    return out


def _card(q: dict, s: dict) -> str:
    v2name = s["v2"]["name"] or "(no short name in the draft)"
    risks = sorted({r for a in s["genai_actions"] for r in a["risks"]})
    change = s["change"]
    genai = ""
    if s["genai_actions"]:
        items = "".join(
            f'<li><span class="aid">{e(a["id"])}</span> {e(a["text"])}'
            f'<span class="tags">{e("; ".join(a["risks"] + a.get("other_tags", [])))}</span></li>'
            for a in s["genai_actions"])
        genai = (f'<details><summary>Generative AI Profile: {len(s["genai_actions"])} suggested '
                 f'action{"s" if len(s["genai_actions"]) != 1 else ""}</summary><ul class="acts">{items}</ul></details>')
    else:
        genai = '<p class="muted small">The Generative AI Profile has no actions for this item.</p>'
    return f"""<article class="card" data-id="{e(q['id'])}" data-function="{e(s['function'])}" data-risks="{e('|'.join(risks))}">
<p class="ref"><span class="id">{e(q['id'])}</span> <span class="muted">· 2.0 draft name: {e(v2name)}</span></p>
<h3>{e(q['question'])}</h3>
<p class="why"><b>Why we ask:</b> {e(q['why'])}</p>
<dl>
<dt>Usually answered by</dt><dd>{e(q['owner'])}</dd>
<dt>Good evidence</dt><dd>{e(q['evidence'])}</dd>
<dt>Red flag</dt><dd>{e(q['red_flag'])}</dd>
</dl>
<div class="slot"></div>
<details><summary>NIST's text: 1.0 and the 2.0 draft <span class="lvl lvl-{e(change['level'])}">{e(LEVEL_LABEL[change['level']])}</span></summary>
<p class="small"><b>AI RMF 1.0 (final):</b> {e(s['v1']['text'])}</p>
<p class="small"><b>SI RMF 2.0 draft:</b> {e(s['v2']['text'])}</p>
<p class="small diff"><b>What changed:</b> {_diff(change['ops'])}</p>
</details>
{genai}
</article>"""


def _trait_change(removed: list[str], added: list[str]) -> str:
    """'Fair – with Harmful Bias Managed' -> 'Fair' reads as a rename; anything else as removed/added."""
    parts, added = [], list(added)
    for r in removed:
        short = next((a for a in added if r.startswith(a + " ")), None)
        if short:
            added.remove(short)
            parts.append(f'"{e(r)}" is now just "{e(short)}"')
        else:
            parts.append(f'"{e(r)}" is gone')
    parts += [f'new: "{e(a)}"' for a in added]
    return "; ".join(parts) + "." if parts else "unchanged."


def render(framework: dict, questions: list[dict]) -> str:
    check_questions(questions, framework)
    subs = framework["subcategories"]
    by_fn: dict[str, list] = {}
    for q in questions:
        by_fn.setdefault(subs[q["id"]]["function"], []).append(q)
    order = ["Govern", "Map", "Measure", "Manage"]

    sections = []
    for fn in order:
        if fn not in by_fn:
            continue
        qs = sorted(by_fn[fn], key=lambda q: list(subs).index(q["id"]))
        cards = "\n".join(_card(q, subs[q["id"]]) for q in qs)
        sections.append(f'<section class="fn" id="{fn.lower()}"><h2>{e(fn)} <span class="count">{len(qs)}</span></h2>'
                        f'<p class="muted">{e(FUNCTION_INTRO[fn])}</p>{cards}</section>')

    summ = framework["change_summary"]
    total = len(subs)
    n_actions = sum(len(s["genai_actions"]) for s in subs.values())
    n_covered = sum(1 for s in subs.values() if s["genai_actions"])
    t1, t2 = framework["trust_characteristics"]["v1"], framework["trust_characteristics"]["v2"]
    src = {s["id"]: s for s in framework["sources"]}
    built = framework["built"]

    js_data = {
        "source": src["v1"]["url"],
        "risks": framework["genai_risks"],
        "questions": [{**{k: q[k] for k in REQUIRED}, "function": subs[q["id"]]["function"],
                       "v1": subs[q["id"]]["v1"]["text"], "v2": subs[q["id"]]["v2"]["text"]} for q in questions],
    }
    fn_options = "".join(f'<option value="{fn}">{fn}</option>' for fn in order if fn in by_fn)
    removed = [c for c in t1 if c not in t2]
    added = [c for c in t2 if c not in t1]

    csp = (f"default-src 'none'; style-src 'sha256-{_sha256(CSS)}'; script-src 'sha256-{_sha256(JS)}'; "
           "img-src 'none'; connect-src 'none'; form-action 'none'; base-uri 'none'")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{csp}">
<meta name="referrer" content="no-referrer">
<title>AI RMF Question Kit</title>
<style>{CSS}</style></head><body><main>
<header>
<p class="kicker">GRC Tools · AI governance</p>
<h1>AI RMF Question Kit</h1>
<p class="lede">NIST's AI Risk Management Framework, turned into the questions a GRC lead actually asks:
who answers each one, what good evidence looks like, and the answer that should worry you.</p>
</header>

<div class="box">
<p><b>What this is.</b> A starter set of {len(questions)} of the framework's {total} items, picked for a company that
<em>buys and uses</em> AI tools rather than training its own models. The same method applies to the rest of the
framework, and to other frameworks (CMMC and ISO 27001 next).</p>
<p><b>How to use it.</b> Read it as a guide, or use it as a worksheet: fill in an owner, a status and your notes for
each question, then download a CSV. Your answers stay in this browser only.</p>
</div>

<div class="box change">
<p><b>What's changing.</b> On 2026-12-09 NIST released a draft successor, the
<b>Super Intelligence Risk Management Framework (SI RMF) 2.0</b> (NIST SP 2400-101, initial public draft;
comments until 2027-02-08). AI RMF 1.0 stays the final version until then. What the draft changes, from comparing the
two texts item by item:</p>
<ul>
<li><b>Same {total} items, same IDs.</b> Mappings built on 1.0 still line up. Each item now also has a short name.</li>
<li><b>Most wording is new:</b> {summ.get('rewritten', 0)} of {total} items have mostly new wording,
{summ.get('reworded', 0)} are reworded, {summ.get('minor', 0)} have minor edits{f", {summ['same']} are unchanged" if summ.get('same') else ""}
(not counting "AI" becoming "SI").</li>
<li><b>Trustworthiness traits ({len(t1)} → {len(t2)}):</b> {_trait_change(removed, added)}</li>
</ul>
<p class="small muted">Each card below shows both texts, with the changes marked.</p>
</div>

<div id="toolbar" class="toolbar" hidden>
<div class="prog"><span class="pbar"><span id="pfill"></span></span> <span id="progress"></span> <span id="shown" class="muted"></span></div>
<div class="filters">
<label>Function <select id="f-function"><option value="">All</option>{fn_options}</select></label>
<label>Status <select id="f-status"><option value="">All</option></select></label>
<label>GenAI risk <small class="muted">(NIST tags)</small> <select id="f-risk"><option value="">All</option></select></label>
</div>
<div class="actions"><button id="export" type="button">Download CSV</button>
<button id="reset" type="button" class="ghost">Clear my answers</button></div>
</div>

{"".join(sections)}

<section class="notes"><h2>Notes from reading NIST's text</h2>
<p class="small muted">Found while turning the documents into data. NIST's wording and tags are shown as published, not corrected.</p>
<ul class="small">{"".join(f"<li>{e(n)}</li>" for n in framework.get("reading_notes", []))}</ul></section>

<footer>
<h2>Sources</h2>
<ul class="small">
<li>{link(src["v1"]["url"], src["v1"]["title"])}: {e(src["v1"]["status"])}.</li>
<li>{link(src["v2"]["url"], src["v2"]["title"])}: {e(src["v2"]["status"])}.</li>
<li>{link(src["genai"]["url"], src["genai"]["title"])}: {e(src["genai"]["status"])}. {n_actions} suggested actions across {n_covered} of the {total} items, each tagged with one or more of 12 risks.</li>
</ul>
<p class="small muted">NIST text retrieved {e(built)}. NIST publications are US government works. Questions, owners, evidence and
red flags are our own wording and not NIST guidance. This is a learning project, not legal or compliance advice.</p>
<p class="small muted">Privacy: answers are saved only in this browser (localStorage) and never sent anywhere; the page's
security policy blocks all network requests. "Clear my answers" removes them.</p>
<p class="small">{link(REPO, "Source code and method on GitHub")} · {link("https://grc.juanbracho.com/", "More GRC tools")}</p>
</footer>
</main>
<script type="application/json" id="kit-data">{_json_for_html(js_data)}</script>
<script>{JS}</script>
</body></html>
"""


def build(root: Path = ROOT) -> Path:
    import yaml
    framework = json.loads((root / "data" / "framework.json").read_text(encoding="utf-8"))
    questions = yaml.safe_load((root / "questions.yaml").read_text(encoding="utf-8"))["questions"]
    out = root / "site" / "index.html"
    text = render(framework, questions)
    if not out.exists() or out.read_text(encoding="utf-8") != text:
        out.parent.mkdir(exist_ok=True)
        out.write_text(text, encoding="utf-8")
    return out
