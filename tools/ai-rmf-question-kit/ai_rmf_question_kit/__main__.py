"""``python -m ai_rmf_question_kit``: rebuild site/index.html from data/framework.json + questions.yaml.
To refresh NIST's text first: ``python -m ai_rmf_question_kit.build_data``."""

import sys

from .site import ROOT, build

if __name__ == "__main__":
    out = build()
    print(f"wrote {out.relative_to(ROOT)}")
    sys.exit(0)
