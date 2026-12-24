"""Build data/framework.json from NIST's own publications.

Sources (all public, US government works):
- AI RMF 1.0 Playbook (JSON): the 72 subcategory statements of AI RMF 1.0 (NIST AI 100-1).
- SI RMF 2.0 Initial Public Draft (PDF, NIST SP 2400-101.ipd): the same 72 IDs, renamed and reworded.
- Generative AI Profile (PDF, NIST AI 600-1): suggested actions, each tied to a subcategory and tagged with risks.

Run by hand when NIST publishes something new: ``python -m ai_rmf_question_kit.build_data``.
The output is committed, so the page never depends on NIST's servers being up.
Every count is checked; if NIST's layout changes, the build stops instead of writing half a file.
"""

import datetime as dt
import difflib
import io
import json
import re
import sys
from pathlib import Path

import httpx
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
USER_AGENT = "Mozilla/5.0 (compatible; GRC-Tools data build; +https://github.com/juanbracho/GRC-Tools)"

SOURCES = {
    "v1": {"title": "AI RMF 1.0 Playbook (NIST AI 100-1 subcategories)",
           "url": "https://airc.nist.gov/docs/playbook.json", "status": "final (AI RMF 1.0, January 2023)"},
    "v2": {"title": "SI RMF 2.0 Initial Public Draft (NIST SP 2400-101.ipd)",
           "url": "https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.2400-101.ipd.pdf",
           "status": "draft, released 2026-12-09, comments until 2027-02-08"},
    "genai": {"title": "Generative AI Profile (NIST AI 600-1)",
              "url": "https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.600-1.pdf", "status": "final (July 2024)"},
}

FUNCTIONS = ["GOVERN", "MAP", "MEASURE", "MANAGE"]
GENAI_PREFIX = {"GV": "GOVERN", "MP": "MAP", "MS": "MEASURE", "MG": "MANAGE"}
GENAI_RISKS = [
    "CBRN Information or Capabilities", "Confabulation", "Dangerous, Violent, or Hateful Content",
    "Data Privacy", "Environmental Impacts", "Harmful Bias and Homogenization", "Human-AI Configuration",
    "Information Integrity", "Information Security", "Intellectual Property",
    "Obscene, Degrading, and/or Abusive Content", "Value Chain and Component Integration",
]
# Trustworthiness characteristics: 1.0 from AI 100-1 section 3; 2.0 read from the draft (checked in parse_v2).
TRUST_V1 = ["Valid and Reliable", "Safe", "Secure and Resilient", "Accountable and Transparent",
            "Explainable and Interpretable", "Privacy-Enhanced", "Fair – with Harmful Bias Managed"]

EXPECTED = {"subcategories": 72, "genai_actions": 211, "genai_subcategories": 49}


class BuildError(Exception):
    """NIST's documents no longer look the way this script expects."""


def clean(text: str) -> str:
    for a, b in {"ﬁ": "fi", "ﬀ": "ff", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "’": "'", "\u00a0": " "}.items():
        text = text.replace(a, b)
    text = re.sub(r"(\w) -(\w)", r"\1-\2", text)        # "third -party" (PDF spacing) -> "third-party"
    text = re.sub(r"\s+([,.;:)])", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def pdf_text(data: bytes) -> str:
    return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)


# ---------- AI RMF 1.0 (Playbook JSON) ----------

def parse_v1(entries: list) -> dict[str, dict]:
    out = {}
    for e in entries:
        sid = clean(e["title"])
        if not re.fullmatch(r"(GOVERN|MAP|MEASURE|MANAGE) \d+\.\d+", sid):
            raise BuildError(f"unexpected Playbook title {e['title']!r}")
        out[sid] = {"text": clean(e["description"])}
    return out


# ---------- SI RMF 2.0 draft (PDF) ----------

_ID_HEAD = re.compile(r"\b(GOVERN|MAP|MEASURE|MANAGE) (\d+)(?:\.(\d+))?:\s")


def parse_v2(text: str) -> tuple[dict[str, dict], dict[str, dict], list[str]]:
    # Drop running headers/footers, then read only the Core tables (after the TOC, before Appendix A).
    text = re.sub(r"SI RMF 2\.0 Initial Public Draft for Public Comment, December 9, 2026", "\n", text)
    text = re.sub(r"\n\s*Page \d+\s*\n", "\n", text)
    start = text.find("Table 2: Categories and subcategories for the GOVERN function.")
    ends = [m.start() for m in re.finditer(r"Appendix A:\s+Descriptions? of SI Actor Tasks", text)]
    end = ends[-1] if ends else -1                      # the last one is the appendix itself, not the TOC
    if start < 0 or end <= start:
        raise BuildError("could not find the Core tables in the SI RMF 2.0 draft")
    core = text[start:end]
    # Prose between tables (section intros, table captions) must not stick to the item above it.
    core = re.sub(r"\n\s*(4\.\d+ (Map|Measure|Manage)\b|Table \d+: )", r"\n@@STOP@@\1", core)

    subs, cats = {}, {}
    heads = list(_ID_HEAD.finditer(core))
    for i, m in enumerate(heads):
        stop = heads[i + 1].start() if i + 1 < len(heads) else len(core)
        body = core[m.end():stop].split("@@STOP@@")[0]
        body = clean(body)
        name, sep, rest = body.partition(": ")
        if not sep or len(name) > 90 or len(name.split()) > 12 or re.search(r"[.()]", name):
            name, rest = None, body          # the draft gives this item no short name (MANAGE 1.4 in the IPD)
        if not rest:
            raise BuildError(f"empty text for {m.group(0)!r}")
        if m.group(3):
            subs[f"{m.group(1)} {m.group(2)}.{m.group(3)}"] = {"name": name, "text": rest}
        else:
            cats[f"{m.group(1)} {m.group(2)}"] = {"name": name, "text": rest}

    toc = re.findall(r"^\s*3\.\d\.\s+([A-Z][^\n]+?)\s+\d+\s*$", text[:text.find("Part 2: SI RMF Core")], re.M)
    trust = list(dict.fromkeys(clean(t) for t in toc))
    if len(trust) != 8:
        raise BuildError(f"expected 8 trustworthiness characteristics in the 2.0 draft, found {trust}")
    return subs, cats, trust


# ---------- Generative AI Profile (PDF) ----------

_ACTION = re.compile(r"\b(GV|MP|MS|MG)-(\d+)\.(\d+)-(\d{3})\b")
_STOPS = re.compile(r"AI Actor Tasks:|AI Actors:|Action ID Suggested Action|\b(GOVERN|MAP|MEASURE|MANAGE) \d+\.\d+:")
# Tags NIST wrote differently from its own list of 12 risks. Mapped, or kept as "other".
RISK_ALIASES = {"Environmental": "Environmental Impacts"}
OTHER_TAGS = ["Civil Rights violations"]          # on GV-1.4-002; not one of the 12 risks
# IDs that appear only as examples in the profile's introduction, not as actions.
PROSE_ONLY = {"GV-1.1-002"}

_TAGS = sorted(GENAI_RISKS + list(RISK_ALIASES) + OTHER_TAGS, key=len, reverse=True)
_TAG_PATTERNS = [(t, re.compile(r"[;\s]*" + r"\s*".join(map(re.escape, t.split())) + r"\s*;?\s*$")) for t in _TAGS]


def split_risks(chunk: str) -> tuple[str, list[str], list[str], list[str]]:
    """The PDF puts the 'GAI Risks' column after the action text. Peel tag names off the end.
    Returns (text, risks, other tags, aliases NIST used instead of the listed risk name)."""
    text, risks, other, aliased = chunk.strip(), [], [], []
    while True:
        for tag, pat in _TAG_PATTERNS:
            m = pat.search(text)
            if m:
                if tag in OTHER_TAGS:
                    other.insert(0, tag)
                else:
                    risks.insert(0, RISK_ALIASES.get(tag, tag))
                    if tag in RISK_ALIASES:
                        aliased.insert(0, tag)
                text = text[:m.start()].rstrip(" ;")
                break
        else:
            return text, list(dict.fromkeys(risks)), other, aliased


def _read_action(lines: list[str]):
    """Action text + tags, ignoring a page number or a footnote that the PDF put after the tags."""
    while lines and re.fullmatch(r"\d{1,3}", lines[-1]):
        lines = lines[:-1]
    cuts = [len(lines)] + [i for i in range(len(lines) - 1, 0, -1) if re.match(r"\d{1,2} [A-Z]", lines[i])]
    for cut in cuts:
        body, risks, other, aliased = split_risks(" ".join(lines[:cut]))
        if risks:
            return body, risks, other, aliased
    return " ".join(lines), [], [], []


def parse_genai(text: str) -> list[dict]:
    text = "\n".join(clean(line) for line in text.split("\n"))
    matches = list(_ACTION.finditer(text))
    actions, seen, bad = [], set(), {}
    for i, m in enumerate(matches):
        aid = m.group(0)
        stop = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        chunk = text[m.end():stop]
        s = _STOPS.search(chunk)
        if s:
            chunk = chunk[:s.start()]
        lines = [ln for ln in chunk.split("\n") if ln.strip()]
        body, risks, other, aliased = _read_action(lines)
        body = clean(body)
        if aid in seen or aid in PROSE_ONLY:
            continue
        if not risks or len(body) < 15:
            bad[aid] = body[:100]                                    # a mention in prose, unless it never reads well
            continue
        seen.add(aid)
        bad.pop(aid, None)
        action = {"id": aid, "subcategory": f"{GENAI_PREFIX[m.group(1)]} {m.group(2)}.{m.group(3)}",
                  "text": body, "risks": risks}
        if other:
            action["other_tags"] = other
        if aliased:
            action["tags_as_written"] = aliased
        actions.append(action)
    unread = {k: v for k, v in bad.items() if k not in seen}
    if unread:
        raise BuildError(f"could not read {len(unread)} action(s): {unread}")
    return actions


# ---------- 1.0 vs 2.0 comparison ----------

def _words(s: str) -> list[str]:
    return re.findall(r"\w+(?:[-'’.]\w+)*|[^\w\s]", s)


def join_tokens(tokens: list[str]) -> str:
    """Words back into text: no space before , . ; : ) and none after (."""
    out = ""
    for t in tokens:
        if out and not (t in ",.;:)" or out.endswith("(")):
            out += " "
        out += t
    return out


def compare(v1: str, v2: str) -> dict:
    """Word-level diff. 'AI' -> 'SI' is the draft's renaming, so it counts as unchanged here
    (the page says so once, instead of highlighting it 200 times)."""
    a, b = _words(v1), _words(v2)
    norm = lambda w: "ai" if w in ("AI", "SI") else w.lower()
    sm = difflib.SequenceMatcher(a=[norm(w) for w in a], b=[norm(w) for w in b], autojunk=False)
    ops = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            ops.append(["=", join_tokens(b[j1:j2])])
        else:
            if i2 > i1:
                ops.append(["-", join_tokens(a[i1:i2])])
            if j2 > j1:
                ops.append(["+", join_tokens(b[j1:j2])])
    ratio = sm.ratio()
    level = "same" if ratio >= 0.999 else "minor" if ratio >= 0.85 else "reworded" if ratio >= 0.5 else "rewritten"
    return {"similarity": round(ratio, 3), "level": level, "ops": ops}


# ---------- assemble ----------

def reading_notes(subs: dict, v2: dict) -> list[str]:
    """Things a careful reader notices in NIST's text. Worked out from the data, so they stay true."""
    notes = []
    no_name = [k for k in subs if not v2[k]["name"]]
    if no_name:
        notes.append(f"In the SI RMF 2.0 draft, {', '.join(no_name)} is the only item without a short name.")
    acts = [(sid, a) for sid, s in subs.items() for a in s["genai_actions"]]
    for sid, s in subs.items():
        if "privacy" in s["v1"]["text"].lower() and s["genai_actions"] and \
                not any("Data Privacy" in a["risks"] for a in s["genai_actions"]):
            notes.append(f"The Generative AI Profile has {len(s['genai_actions'])} actions for {sid} (privacy risk), "
                         "and none of them is tagged \"Data Privacy\". Filtering by that risk won't show this item.")
    for tag in OTHER_TAGS:
        ids = [a["id"] for _, a in acts if tag in a.get("other_tags", [])]
        if ids:
            notes.append(f"{', '.join(ids)} is tagged \"{tag}\", which is not one of the profile's own 12 risks. Shown as written.")
    for raw, canon in RISK_ALIASES.items():
        ids = [a["id"] for _, a in acts if raw in a.get("tags_as_written", [])]
        if ids:
            notes.append(f"{len(ids)} actions are tagged \"{raw}\" instead of \"{canon}\"; counted as {canon}.")
    if PROSE_ONLY:
        notes.append(f"{', '.join(sorted(PROSE_ONLY))} appears only as an example in the profile's introduction; "
                     f"there is no action with that ID, so the profile has {len(acts)} actions, not {len(acts) + len(PROSE_ONLY)}.")
    return notes



def assemble(playbook: list, v2_text: str, genai_text: str, retrieved: str) -> dict:
    v1 = parse_v1(playbook)
    v2, cats, trust_v2 = parse_v2(v2_text)
    actions = parse_genai(genai_text)

    if len(v1) != EXPECTED["subcategories"] or set(v1) != set(v2):
        missing = sorted(set(v1) ^ set(v2))
        raise BuildError(f"1.0 has {len(v1)} items, 2.0 has {len(v2)}; not in both: {missing}")
    unknown = sorted({a["subcategory"] for a in actions} - set(v1))
    if unknown:
        raise BuildError(f"GenAI actions point to unknown subcategories: {unknown}")
    covered = {a["subcategory"] for a in actions}
    if len(actions) != EXPECTED["genai_actions"] or len(covered) != EXPECTED["genai_subcategories"]:
        raise BuildError(f"GenAI Profile: {len(actions)} actions over {len(covered)} subcategories "
                         f"(expected {EXPECTED['genai_actions']} over {EXPECTED['genai_subcategories']})")

    def order(sid):
        f, n = sid.split(" ")
        c, s = n.split(".")
        return FUNCTIONS.index(f), int(c), int(s)

    subcategories = {}
    for sid in sorted(v1, key=order):
        subcategories[sid] = {
            "function": sid.split(" ")[0].title(),
            "category": sid.split(".")[0],
            "v1": v1[sid],
            "v2": v2[sid],
            "change": compare(v1[sid]["text"], v2[sid]["text"]),
            "genai_actions": [{k: v for k, v in a.items() if k != "subcategory"}
                              for a in actions if a["subcategory"] == sid],
        }
    notes = reading_notes(subcategories, v2)
    levels = {}
    for s in subcategories.values():
        levels[s["change"]["level"]] = levels.get(s["change"]["level"], 0) + 1
    return {
        "built": retrieved,
        "sources": [{"id": k, **v, "retrieved": retrieved} for k, v in SOURCES.items()],
        "trust_characteristics": {"v1": TRUST_V1, "v2": trust_v2},
        "genai_risks": GENAI_RISKS,
        "categories_v2": cats,
        "change_summary": levels,
        "reading_notes": notes,
        "subcategories": subcategories,
    }


def fetch(client: httpx.Client, url: str) -> bytes:
    r = client.get(url)
    r.raise_for_status()
    return r.content


def main(argv=None) -> int:
    today = dt.datetime.now(dt.UTC).date().isoformat()
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=60, follow_redirects=True) as client:
        playbook = json.loads(fetch(client, SOURCES["v1"]["url"]))
        v2_text = pdf_text(fetch(client, SOURCES["v2"]["url"]))
        genai_text = pdf_text(fetch(client, SOURCES["genai"]["url"]))
    try:
        data = assemble(playbook, v2_text, genai_text, today)
    except BuildError as e:
        print(f"build stopped: {e}", file=sys.stderr)
        return 1
    out = ROOT / "data" / "framework.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)}: {len(data['subcategories'])} subcategories, "
          f"{sum(len(s['genai_actions']) for s in data['subcategories'].values())} GenAI actions, "
          f"changes {data['change_summary']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
