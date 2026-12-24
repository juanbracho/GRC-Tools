# AI RMF Question Kit

> NIST's AI Risk Management Framework, turned into the questions a GRC lead actually asks: who answers each one, what good evidence looks like, and the answer that should worry you. It also shows what NIST's new 2.0 draft changes.

**Live page: [https://grc.juanbracho.com/ai-rmf-question-kit/](https://grc.juanbracho.com/ai-rmf-question-kit/)**. Locally, open `site/index.html`.

## Why this matters (the GRC idea)

Frameworks are written as outcomes ("Mechanisms are in place to inventory AI systems"). Nobody at a company can act on that sentence. The real work is translating it into a question someone can answer ("Do we have a list of every AI tool people here use, including the ones built into software we already pay for?"), knowing who should answer it, and knowing what proof to ask for. That translation is most of what a GRC program does.

This kit does it for 22 of the framework's 72 items, picked for a company that **buys and uses** AI tools (most companies) rather than one that trains its own models. The same method applies to the rest of the framework and to other frameworks.

## What it does

For each of the 22 items, one card with:
- **The question**, in plain language.
- **Why we ask**: the risk behind it.
- **Usually answered by**: a role, such as Privacy, IT / Security or Vendor risk.
- **Good evidence**, and a **red flag** (the answer that should worry you).
- A **worksheet**: owner, status and notes. Saved only in your browser. **Download CSV** exports it all.
- **NIST's text**: the AI RMF 1.0 wording, the SI RMF 2.0 draft wording, and what changed, word by word.
- **Generative AI Profile actions**: NIST's suggested actions for that item, with their risk tags.

At the top, a summary of what the 2.0 draft changes. At the bottom, notes on oddities found in NIST's own documents.

Example card (GOVERN 1.6):
> **Do we have a list of every AI tool and AI feature people here use, including the ones built into software we already pay for?**
> *Why we ask:* You can't assess, monitor or switch off what you don't know exists. Most AI arrives as a new feature inside an existing app, not as a new purchase.
> *Red flag:* The list only contains tools someone remembered to request.

## Quick start

```bash
cd tools/ai-rmf-question-kit
python3.12 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m ai_rmf_question_kit                # rebuild the page from data/ + questions.yaml
.venv/bin/python -m ai_rmf_question_kit.build_data     # re-read NIST's documents (when NIST publishes something new)
.venv/bin/python -m pytest -q                          # tests
```

## How it works: decisions

**NIST's words and ours are kept apart.** `data/framework.json` holds only NIST's text, built by a script from NIST's own files. `questions.yaml` holds only our wording. The page shows both side by side, so a reader can always check our translation against the source.

**Built on 1.0, showing 2.0.** On 2026-12-09 NIST released a draft successor, the *Super Intelligence Risk Management Framework (SI RMF) 2.0* (renamed after a federal executive order). Version 1.0 is still the final version, and the Playbook and Generative AI Profile are written for it, so the kit is built on 1.0. Each card shows the draft's wording next to it. The draft keeps the same 72 item IDs, so nothing has to be re-mapped when it becomes final.

**The comparison ignores the rename.** The draft replaces "AI" with "SI" almost everywhere. Highlighting that on all 72 items would hide the real changes, so the word-by-word comparison treats AI and SI as the same word and says so once. Result: 45 items have mostly new wording, 23 are reworded, 3 have minor edits, 1 is unchanged.

**The data build refuses to guess.** PDFs are messy (footnotes and page numbers land in the middle of tables). The build checks every count: 72 items in each version, 211 Generative AI actions over 49 items, every risk tag one of NIST's 12. If NIST changes its layout, the build stops instead of writing half a file.

**NIST's quirks are reported, not fixed.** Reading the documents closely turned up oddities. The draft gives one item no short name. The Generative AI Profile's privacy-measurement actions are not tagged "Data Privacy". One action carries a tag that isn't one of the profile's own 12 risks, and some use "Environmental" for "Environmental Impacts". One action ID appears only as an example in the introduction. The page lists these and shows NIST's text as published.

**A deployer's starter set, not all 72.** Many items are about building and testing models. A company using AI vendors mostly needs inventory, ownership, vendor terms, human oversight, privacy, security, a way to switch things off, and incident notice. Those 22 come first.

**Answers never leave the browser.** The worksheet uses the browser's local storage. The page's security policy blocks all network requests, so there's nowhere for the data to go. "Clear my answers" deletes it.

**The CSV can't run formulas.** A spreadsheet treats a cell starting with `=`, `+`, `-` or `@` as a formula, which is a known way to attack whoever opens the file. Cells like that are prefixed with `'` so they show as text.

**One static page, nothing to break.** There's no server and no daily job, and the page works without JavaScript (the worksheet just doesn't appear). Same security approach as the other tools: everything escaped, https links only, and a strict Content-Security-Policy that allows only the page's own style and script.

## How the output was checked

- **17 automated tests**: the parsers on samples copying NIST's real layouts (footnotes, page breaks, the quirks above); the counts in the committed data; every question pointing at a real NIST item with no empty fields; escaping of hostile text; the security policy hashes; https-only links; no HTML built from strings in the script; CSV formula protection (run in Node).
- **Spot-checks against NIST's PDFs** for risk tags and item text, including the oddities above.
- **The data build run twice**, once from saved copies and once live from NIST, with byte-identical output.
- **Browser check**: desktop and 390 px wide, dark and light mode, JavaScript off. Saving, reloading, filters and the CSV were checked, with no console errors.
- **Two bugs caught before publishing**: a name rule that was too strict made it look as if the draft gave a second item no name (it does have one, just a long one), and the comparison counted the AI→SI rename as a change, which skewed the headline numbers.
- **Not checked by a second person yet**: whether every question, owner and evidence line is the best one. That is judgment, and feedback is welcome.

## What a real (commercial) tool does better

Commercial GRC and AI-governance platforms typically map the AI RMF to other frameworks (such as ISO/IEC 42001 and the EU AI Act), collect evidence automatically from your systems, assign tasks to real people with reminders, keep an audit trail, and cover all 72 items. This kit does none of that. It shows the thinking those tools are built on: what to ask, who answers, and what proof is good enough.

## Data format

CSV columns use the shared fields across these tools: `control_id` (for example `GOVERN 1.6`), `source` and `date`, plus the question fields and your answers. See `schema.json`.

## Limits and ethics

- A learning project. It's not legal or compliance advice, and it's not NIST guidance. The questions are our own wording.
- 22 of 72 items, for a company using AI rather than building it.
- The 2.0 text is a **draft** and will change. The data will be rebuilt when NIST publishes the final version.
- NIST publications are US government works. They're quoted with links to the originals.

## How I built this with AI

I decided what the tool is for (showing a GRC hiring manager how a framework becomes real work), who it serves (a company that uses AI vendors), and that it should be a starter set with a CSV and browser-only storage. I also asked for it to include the Generative AI Profile and to be as current as possible.

Claude researched NIST's current documents, found the 2.0 draft released two weeks earlier, and read it in full. It wrote the data build, the page and the tests, and drafted the questions. I reviewed the finished page, questions included, before publishing it.

What the AI got wrong, and how it was caught:
- A rule that was too strict made it look as if NIST's draft left a second item unnamed. It was caught by reading the PDF text before trusting the result.
- The comparison treated the AI→SI rename as a change. An automated test caught it.
- On the first pass, the risk-tag filter seemed broken, because the privacy item didn't show up under "Data Privacy". Checking NIST's source showed NIST simply doesn't tag those actions that way. The page now says so instead of quietly "fixing" NIST.

## License

MIT. See `LICENSE`.
