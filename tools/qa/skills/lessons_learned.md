# Lessons learned (2026-12-17): apply to EVERY product, not only the one they came from

These come from real problems that reached a human tester. Look for the same kind of fault on every product, screen and build you test.

## Test the way a real client would, not the way the demo was prepared
1. **Use a fresh company, not the demo one.** Register a new company, add people by hand, upload your own files. A demo company hides faults behind tuned data (names the questions were rehearsed for, a table the tests expect). "Works on the demo" is never a pass.
2. **Never call the demo "correct" and the real thing "buggy" without reproducing it on a fresh company.** Sort every report into one of: product bug, setup difference, missing feature, outdated test. Try to reproduce before you report.
3. **Slow is not broken, but report slowness.** A cold start or first load can take 1 to 2 minutes. Retry before reporting an error, and say how long it took.

## Questions and answers
4. **Ask every question in at least five wordings** ("how many employees", "total number of active employees", "give me the employee count"). The facts must agree. A refusal for one wording and an answer for another is a bug.
5. **Change the data and ask again.** Counts and lists must follow the real data: 0, 1, many, and after someone is added, deleted or deactivated. "None created" must say so plainly.
6. **A role or department word in a question (CEO, Sales, Manager) must not replace the real answer.** "What discount needs CEO approval?" is a document question; the answer comes from the file, with its source named.

## Compare the parts with each other
7. **What the server accepts, what the app sends and what the screen promises must agree.** A file type the server accepts but the desktop app silently ignores is a bug (CSV). List all three and compare.
8. **Check every shipped build against the deployed one before installing it.** Product name, window title, folder prefixes, offline page and size must match unless the change is intended. A build from an old source looks fine and quietly changes the branding. Know which source produced the deployed build.
9. **Words in emails and screens:** no "demo", "test", internal codes, placeholder names or example values (an example "EMP004" shown to the first person) in anything a real client reads. Check the emails too, with a real inbox.

## Controls, links and states
10. **A greyed-out button must say what is missing.** An empty list must say why (nobody below you, no tables yet). A suggested value must be right for this user (the next free number, not a fixed example).
11. **Links that work once** (personal download links, one-time codes) must give a clear message the second time and a way to recover that a non-owner can use. Test the second use and the recovery.
12. **Many identical requests at once.** Send every write action many times in parallel. A 500 under parallel use (a bulk update on the same rows) is a bug even if one request alone works.

## The tests and gates themselves
13. **A gate that passes while a step crashed is not a pass.** Every step must print PASS or FAIL. A caught error that is only logged is a hidden failure.
14. **Test scripts must not depend on demo data** (company IDs, people's names, a table that only the demo had). They must create what they need on a fresh company, or fail with a clear "missing prerequisite" message.
15. **Prove a fix on the live thing**, not only in a unit test: drop the file, press the button, read the screen.

## Operating safely (testers and fixers)
16. Before deleting any company, people or files: take a dump, run a trial inside a transaction that rolls back, read the counts, then commit. Never touch production from a QA run.
17. Keep one change small and the identity unchanged: a fix to a file-type list must not change the app's name, title or folders.

## Added 2026-12-18 (tester: Connections and AI Assistant)
18. **A feature that needs outside tools is not finished.** If a screen tells the user to use Power Automate, Zapier, JSON, a webhook or an API to do what the product claims ("Email documents to GenBi"), report it. The user's own mail and files must be enough, or the screen must say plainly what to do by hand.
19. **A calculation question must return the calculation.** "Total Actual by Department (as a chart)" must give totals per group, name the highest and lowest, and draw the chart. Raw rows, a refusal or "could not verify" is a bug. A computed number is new by nature, so a check that only accepts numbers already in the text will wrongly reject it: check computed numbers against the data instead. Also test that two files with the same table are not silently added together.
