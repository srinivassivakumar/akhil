# Stack skill: database and data (MongoDB, Postgres, Prisma)

Use when numbers, dates or records are wrong, missing or deleted. Name the layer: "data", then read the query, the schema and the migration.

## Checks the tester runs
- Totals equal the sum of their parts; counts equal the number of listed rows; a filtered view is never larger than the whole.
- Dates: save and read back a date at 23:30 IST, at midnight, at month end and on 29 Feb. The screen must show the same calendar day the user chose. Compare a UTC value with the IST screen (licence valid till showing one day late).
- Re-import or re-sync the same file twice. Nothing may be duplicated, and nothing the user created may disappear.
- Run with an empty folder, an empty table and a very large one. An empty source must never delete existing records.
- Delete a parent record and check what happens to its children (goals, tables, files).
- Money and quantities: no floating-point rounding errors; show the same value everywhere.

## Where data bugs usually come from (for the fixer)
- Time zones: store UTC, convert once at the edge to the user's zone, and compare dates as calendar days in one zone. Never build a date from a string without a zone.
- Cascades: a `onDelete: Cascade` relation or a `deleteMany` in a re-read job removes more than intended. Prefer soft delete or replace-in-a-transaction, and test the child records afterwards.
- Transactions: work that must succeed or fail together (delete old chunks and write new ones) belongs in one transaction with a time limit that fits the data size.
- Empty-source guard: a sync that treats "nothing found" as "everything was removed" will wipe data. Require a positive signal before deleting.
- Indexes and slow lists: add an index for the filter and sort used by every list; avoid loading a child for each row in a loop (N+1).
- Schema changes: write the migration by hand where the room runs migrations manually, and test it on a copy of real data first.
- Mongo specifics: `ObjectId` versus string ids, missing fields in older documents, `$lookup` size limits, and unique index errors that surface as 500.

## Evidence the fixer must leave
A test with the exact data that failed (the date, the empty folder, the duplicate) and the expected stored result.
