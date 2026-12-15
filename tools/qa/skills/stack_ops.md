# Stack skill: run, deploy and first-run behaviour

Use when an app will not start, closes, is slow to download or behaves differently on another machine.

## Checks the tester runs
- Cold start: restore a clean snapshot, open the app as a brand-new user with no accounts, keys or prior state. Note every step that needs help (no Microsoft account on this laptop).
- Open every app of the product together, then one after another. None may close another unless that is intended and documented.
- Run through the public address with a slow link: the first byte, the download speed and "Failed to fetch" messages.
- Use a one-time link twice, cancel it halfway and retry it. Expect a clear message and a working retry.
- Click every settings control, including Disconnect and Delete. Each must ask first, and a non-owner must be able to recover.
- Restart the server in the middle of a task and reopen the app. It must recover or say what happened.

## Where run and deploy bugs usually come from (for the fixer)
- Single-instance locks or a shared port make one app stop another: use a per-app lock name.
- A server that sleeps or restarts returns 502 and the desktop shell shows a blank page: show the offline page with a Try again button and retry automatically.
- Large downloads through a shared tunnel are slow: serve them from a closer or direct path, or resume the download.
- Environment drift between testing, production and the repository: keep one source of truth, compare them in the release gate, and fail the build on a difference.
- Secrets in guides, chats and repositories: keep them in a secrets store; the tester reads logins from there only.
- Logs: every failure the user sees should have a matching server log line with a request id.

## Evidence the fixer must leave
A script or test that reproduces the failing start-up or deploy step and passes after the change.
