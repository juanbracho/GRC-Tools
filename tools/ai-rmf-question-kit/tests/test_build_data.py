"""Data build: parsers on small hand-made samples that copy NIST's real layouts, plus checks on the
committed data/framework.json. No network."""

import json
from pathlib import Path

import pytest

from ai_rmf_question_kit import build_data as b

ROOT = Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "data" / "framework.json").read_text(encoding="utf-8"))

V2_SAMPLE = """3.1. Valid and Reliable       17
3.2. Safe         18
3.3. Secure and Resilient       19
3.4. Accountable and Transparent      19
3.5. Explainable and Interpretable      20
3.6. Privacy-Enhanced       21
3.7. Fair         21
3.8. Accurate with Systematic Error Managed    22
Part 2: SI RMF Core 23
Table 2: Categories and subcategories for the GOVERN function.
GOVERN 4: Establishing a risk culture: Teams are committed to a culture.
GOVERN 4.3: Establishing SI incident response and information-sharing processes: Monitoring
systems are established (see Section 3.1).
SI RMF 2.0 Initial Public Draft for Public Comment, December 9, 2026
Page 28
4.2 Map
The MAP function establishes the context. This prose must not stick to GOVERN 4.3.
Table 3: Categories and subcategories for the MAP function.
MANAGE 1.4: Residual risks (see Section 1.3) to both downstream acquirers of SI systems and end
users are tracked (see GOVERN 1.1).
Appendix A:
Descriptions of SI Actor Tasks from Figure 1 and Table 1
"""


def test_v2_names_text_and_stops():
    subs, cats, trust = b.parse_v2(V2_SAMPLE)
    assert subs["GOVERN 4.3"]["name"] == "Establishing SI incident response and information-sharing processes"
    assert subs["GOVERN 4.3"]["text"] == "Monitoring systems are established (see Section 3.1)."   # no prose, no footer
    assert subs["MANAGE 1.4"]["name"] is None                         # the draft really has no name here
    assert subs["MANAGE 1.4"]["text"].startswith("Residual risks")
    assert cats["GOVERN 4"]["name"] == "Establishing a risk culture"
    assert trust[-1] == "Accurate with Systematic Error Managed" and len(trust) == 8


GENAI_SAMPLE = """GV-1.1-002 corresponds to the second suggested action for Govern 1.1). AI RMF functions are tagged as follows:
GOVERN 1.1: Legal and regulatory requirements involving AI are understood, managed, and documented.
Action ID Suggested Action GAI Risks
GV-1.1-001 Align GAI development and use with applicable laws and regulations. Data Privacy; Harmful
Bias and Homogenization
AI Actor Tasks: Governance and Oversight
MS-2.11-004
Review, document, and measure sources of bias in GAI training data.
Harmful Bias and Homogenization
15 Winogender Schemas is a sample set of paired sentences which differ only by gender.
37
MS-2.12-002 Document anticipated environmental impacts of model development. Environmental
GV-1.4-002 Establish policies that address illegal use of GAI. Data Privacy; Civil Rights violations
GV-3.2-005 Engage in threat modeling to anticipate potential risks. Information Security AI Actors: AI Design
"""


def test_genai_layout_quirks():
    acts = {a["id"]: a for a in b.parse_genai(GENAI_SAMPLE)}
    assert "GV-1.1-002" not in acts                                   # example in the intro, not an action
    assert acts["GV-1.1-001"]["risks"] == ["Data Privacy", "Harmful Bias and Homogenization"]
    assert acts["MS-2.11-004"]["risks"] == ["Harmful Bias and Homogenization"]   # footnote + page number skipped
    assert "Winogender" not in acts["MS-2.11-004"]["text"]
    assert acts["MS-2.12-002"]["risks"] == ["Environmental Impacts"]
    assert acts["MS-2.12-002"]["tags_as_written"] == ["Environmental"]
    assert acts["GV-1.4-002"]["other_tags"] == ["Civil Rights violations"]
    assert acts["GV-3.2-005"]["risks"] == ["Information Security"]       # "AI Actors:" stops the action


def test_unreadable_action_stops_the_build():
    with pytest.raises(b.BuildError):
        b.parse_genai("MG-9.9-001 Some action text with no risk tag at all.\n")


def test_compare_ignores_the_rename_only():
    same = b.compare("AI systems are monitored.", "SI systems are monitored.")
    assert same["level"] == "same" and all(op == "=" for op, _ in same["ops"])
    changed = b.compare("Privacy risk is examined.", "Privacy risk is evaluated and tested.")
    assert ["-", "examined"] in changed["ops"] and changed["level"] != "same"


def test_counts_mismatch_stops_the_build():
    with pytest.raises(b.BuildError):
        b.assemble([{"title": "GOVERN 1.1", "description": "x"}], V2_SAMPLE, GENAI_SAMPLE, "2026-12-22")


# ---- the committed data ----

def test_committed_data_counts():
    subs = DATA["subcategories"]
    assert len(subs) == 72
    assert sum(len(s["genai_actions"]) for s in subs.values()) == 211
    assert sum(1 for s in subs.values() if s["genai_actions"]) == 49
    assert len(DATA["genai_risks"]) == 12
    assert sum(DATA["change_summary"].values()) == 72
    assert all(r in DATA["genai_risks"] for s in subs.values() for a in s["genai_actions"] for r in a["risks"])


def test_only_manage_1_4_lacks_a_short_name():
    # A too-strict name rule once dropped GOVERN 4.3's long name and made a false claim about NIST's draft.
    assert [k for k, s in DATA["subcategories"].items() if not s["v2"]["name"]] == ["MANAGE 1.4"]
    names = [s["v2"]["name"] for s in DATA["subcategories"].values() if s["v2"]["name"]]
    assert all(len(n) < 90 and "." not in n for n in names)


def test_sources_are_nist_https():
    assert all(s["url"].startswith("https://") and "nist.gov" in s["url"] for s in DATA["sources"])
