# Escape log

One row per bug a human found that our testing missed. Columns: bug id, which check should have caught it, why it slipped through, and the check or skill added. Add a row the same day a new human-found bug arrives, then add its corpus file in `qa-data/corpus/`.

| Bug | Should have been caught by | Why it slipped through | Added |
|---|---|---|---|
| GB-009 chart bar click | click-effect check | no test clicked chart bars; the release gate has no browser steps | `click_effect.py`, corpus GB-009 |
| GB-010 stale "What if" | selector check | selectors were never changed during testing | `click_effect.py`, corpus GB-010 |
| GB-011 hierarchy differs | cross-role invariant | the fuzz test checked for crashes, not for equal content | `invariants.py`, corpus GB-011 |
| GB-012 count without names | count-equals-names invariant | AI limits test checked speed, not answer content | `invariants.py`, corpus GB-012 |
| GB-014 button not level | alignment check | no layout assertions | `layout.py`, corpus GB-014 |
| GB-015 bare T and L | text lint | numbers were checked for being computed, not for readable units | `text_lint.py`, corpus GB-015 |
| PQ-003 Disconnect with no confirm | control sweep | tests followed built flows and never clicked settings controls | `controls.py`, corpus PQ-003 |
| GB-025 mixed digit grouping | number-style check | the chart was fixed to Lakhs but the AI sentence and a table still used international grouping; no check compared styles on one screen | `plausibility.py`, corpus GB-025 |
| GB-026 refusal depends on wording | question-variants check | each AI question was tried in one wording only | `invariants.py`, collector asks three wordings, corpus GB-026 |
| GB-027 internal codes on screen | text lint (warn) | nothing read the screen as a first-time user | `text_lint.py`, corpus GB-027 |

Agent false positives seen on the first live run (2026-12-15): the reviewer claimed GB-005 was still visible because a pop-up said "Expires in 17 hours" for a contract ending the next morning, which is correct; the "11/15/2026" date comes from the test VM's browser locale, not the product. Every agent finding needs a person (or a deterministic check) to confirm it before it is called a bug.
| FO-001 / GB-022 / AS-001 database refusals in logs | log check (`--logs`) | nobody read the VM logs; the tests only looked at screens and API answers. FinOps was also silently never creating some jobs | `server_logs.py`, `logs.py`, `akhil qa PRODUCT --logs` |
