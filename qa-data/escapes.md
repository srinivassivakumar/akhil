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
