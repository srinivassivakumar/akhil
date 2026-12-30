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
| PQ-035 upload box in the app | golden answer for the app's Vendor documents | browser tests used the server edition, where the box is allowed; nobody looked in the real .exe | corpus PQ-035; real-app test full_demo.mjs D4 |
| PQ-036 Ask 7%/9% quotes | golden answer with RFQ-5001 and both sellers | Ask was tested with its example questions only, not the tester's own wording | corpus PQ-036; full_demo.mjs E7 |
| PQ-037 122 of 122 reviewed with a failure | reviewed count must equal reviews that finished | tests ran with a healthy AI; no test made one review fail | corpus PQ-037; backend test_bug_report_2026_12_24.py (real Bedrock) |
| PQ-038 INV-2022 missing from Problems | same bills in Do not pay and Problems | each tab was checked alone, never against the other | corpus PQ-038; full_demo.mjs E4 |
| PQ-039 INV-2010 different reasons | same facts in Do not pay and Ask | Ask answers were checked for numbers, not compared with the other tabs | corpus PQ-039; full_demo.mjs E7 |
| PQ-040 vendor-said looked unsaved | the saved row must be listed | the test read the database, not the screen | corpus PQ-040; full_demo.mjs C35 |
| PQ-041 calendar button did nothing | click-effect check | the test account always had dates to come, so the empty case never ran | corpus PQ-041; full_demo.mjs C29 (before and after a paper) |
| PQ-042 Still waiting for missing | list must name the seller ticked after the date | the test ticked sellers only before writing the request, in guide order | corpus PQ-042; full_demo.mjs C8b (BUG2=1) |
| PQ-043 attention list not live | selector-stale check | the test reloaded the page before checking, which hid the bug | corpus PQ-043; reload removed from full_demo.mjs C32 |
| PQ-044 Paid Users (0) with a row | count equals names | the admin tab was only checked with paid customers in it, never empty | corpus PQ-044; room_empty_check.mjs |
| PQ-045 grades stop at C | golden answer: the big test has a D | the grade test used a data set where two problems were enough; nobody checked that every grade can appear on the guide's own files | corpus PQ-045; backend tests on tests/data/guide_big_test; full_demo.mjs Suppliers A to D |
| PQ-046 reply file from anywhere | golden answer: files only from the Procurement folder | the app's rule (files only through its folders) was checked for uploads, not for every file box on every screen | corpus PQ-046; full_demo.mjs C15 (no file box, Word and PDF from Procurement) |
| PQ-047 signed copy from anywhere | same as PQ-046 | found while fixing PQ-046: a sweep for every type=file box would have caught both | corpus PQ-047; full_demo.mjs C21 |
| PQ-048 'No papers yet' dead end | same as PQ-046 | the PQ-046 fix removed a way in and only tested the path where a file was already in the folder; nobody tried the empty screen as a first-time tester | corpus PQ-048; full_demo.mjs C15/C21 (refused file, Choose a file) |
| PQ-049 refusal line stays after the right file arrives | same as PQ-048 | the PQ-048 test pressed Choose a file again (which cleared the line) and never tried the tester's way: copy into the folder and wait on the same page | corpus PQ-049; full_demo.mjs C15a/C15b/C21 |
| PQ-050 picker reached outside the app folder; owner wanted upload-or-paste | same as PQ-046 | my fixes kept guessing the design (list, folder browser) instead of asking; no check tried picking from Downloads, Exports or the top folder | corpus PQ-050; full_demo.mjs C15 (outside, Exports, top folder refused; paste works) |
| PQ-051 next-day review says the files changed | full check 2026-12-30 | every test ran within one day, so the date inside the review fingerprint was never crossed | corpus PQ-051; test_bug_report_2026_12_29.py new-day test; full_demo.mjs Try again (diag/backdate.sh) |
| PQ-052 second review press says 'stopped' | full check 2026-12-30 | no test pressed the button twice | corpus PQ-052; full_demo.mjs Try again (second press) |
| PQ-053 twin file from Downloads accepted | same as PQ-050 | the content check could not see where a file is; no test picked an identical copy from outside | corpus PQ-053; desktop/pick.test.js; full_demo.mjs C15 (Downloads twin, Exports, Inbox, top folder) |
| PQ-054 upload words poured into the paste box | owner design | I put the file's words in the box 'to check'; nobody asked whether upload and paste are one-or-the-other | corpus PQ-054; full_demo.mjs C15 (no paste box with a file; paste hides upload) |
| PQ-055 papers moved out of Procurement | old design | the sorting feature moved files on the PC; no check that the person's files stay put (also in the local edition) | corpus PQ-055; test_folders.py; full_demo.mjs D1-D6; old_app_check.mjs |
| PQ-056 refusal undone by a same-named older paper | found in my own run | the bug-4 auto-use matched by name only | corpus PQ-056; full_demo.mjs C15 (Downloads twin after the same name was filed) |

Agent false positives seen on the first live run (2026-12-15): the reviewer claimed GB-005 was still visible because a pop-up said "Expires in 17 hours" for a contract ending the next morning, which is correct; the "11/15/2026" date comes from the test VM's browser locale, not the product. Every agent finding needs a person (or a deterministic check) to confirm it before it is called a bug.
| FO-001 / GB-022 / AS-001 database refusals in logs | log check (`--logs`) | nobody read the VM logs; the tests only looked at screens and API answers. FinOps was also silently never creating some jobs | `server_logs.py`, `logs.py`, `akhil qa PRODUCT --logs` |
