# Stack skill: Node API (Express or NestJS)

Use when a request fails, returns the wrong data, or a role sees different data. Name the layer: "API route", then read the controller, the guard and the service.

## Checks the tester runs on every route
- Send each input empty, wrong type, too long, with emoji, with a null character, and with a script tag. Expect a clear 400 with a readable message, never a 500 and never the raw error text.
- Call each route with no login, with the wrong role and with another company's id. Expect 401 or 403 and no data.
- Pages: ask for page 0, page 1, the last page, past the last page, a huge page size, a negative size. Expect clamped values, the true total, and a stable order. Counts must match the list.
- Ask the same thing twice and expect the same answer. Ask it from two roles and compare what should match (organisation chart).
- Slow upstream (AI model, mail, storage): the route must give up in a set time and answer with what it has, not hang.
- Large body: a file at the limit, one byte over, and a very big batch. Expect a quick, polite refusal.

## Where API bugs usually come from (for the fixer)
- Validation at the edge: define the allowed shape once (DTO with class-validator in Nest, zod or Joi in Express) for body, query and params. Check dates for real calendar validity and a sane year, names for allowed characters, ids for format.
- Error handling: an `async` handler that throws without a catch becomes an unhandled rejection or a 500. Use one exception filter or error middleware that maps known errors to 4xx and logs the rest with a request id.
- Scoping: a query that filters by the signed-in user's role returns different data per role. Decide the rule per feature (organisation chart is the same for everyone) and put it in the service, not in the screen.
- Defaults that silently cap: `take: 500` with no paging hides data. Return `items`, `total`, `page`, `pageSize`.
- AI answer routes: answer from structured data (a count, a list of names) before the model; give the model only evidence; refuse when there is none; verify every citation exists.
- Config drift: values read from the environment must have the same names and defaults in testing and production; fail at start if one is missing.
- One-time links and codes: make them idempotent (a cancelled download can be retried), expire them by time, and tell the user the reason when one fails.
- Email and notifications: validate the address, handle a bounce, and show the user a message.

## Evidence the fixer must leave
A route-level test (status, body shape, role) for the exact request that failed.
