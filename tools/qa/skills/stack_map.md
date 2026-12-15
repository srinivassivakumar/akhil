# Past bugs mapped to the layer that caused them

Plain-language guide for the owner and the fixer: each human-found bug, the layer, the usual cause and the skill file that covers it. GenBi uses NestJS, Prisma and Postgres with a React 19 front end, which is the same Node, API and React pattern as MERN with a different server framework and database.

| Bug | Layer | Usual cause | Skill |
|---|---|---|---|
| Chart bar click does nothing | React | handler missing or on the wrong SVG element | stack_react |
| "What if it comes in" does not update | React | state copied once, not derived; effect missing a dependency | stack_react |
| View Hierarchy differs per employee | API and data | query scoped by role instead of whole organisation | stack_node_api |
| Assistant gives count, no names | API (AI route) | structured answer returns only a number; no list step | stack_node_api |
| Time machine button not level | React and CSS | flex row without alignment for the button | stack_react |
| Bare T or L on axes, "86.5T" | React | no single number formatter | stack_react |
| Range "3,46,000 to 3,46,000", error "about 0" | API and data | forecast on flat history reported as certain | stack_node_api |
| "Asha RaoCEO", title twice, overlapping boxes | React and CSS | missing spacing, duplicated element, wrong layout | stack_react |
| "Assign to" list empty | API and data | list built from a query that excludes everyone | stack_node_api |
| Assistant invents facts and citations | API (AI route) | no evidence check before the model answers | stack_node_api |
| Contract pop-ups wrong window or text | API jobs and data | time-window comparison and message built separately | stack_data |
| PDF cannot be viewed | API and React | content type or viewer missing for one file type | stack_node_api |
| Role and department accept "abc" | API | no validation of the allowed values | stack_node_api |
| Due date "07-07-202778" accepted | API and React | date not validated for year and calendar | stack_node_api |
| Licence valid-till one day late | data | UTC date shown in IST | stack_data |
| Admin app closes when Employee opens | run and deploy | single-instance lock shared by both apps | stack_ops |
| Email sender Disconnect, owner only | React and API | no confirmation, no recovery for another admin | stack_ops |
| Code sent to a mistyped address bounces | API | address not validated, bounce not shown | stack_node_api |
| Download link fails on retry | API and run | one-time token is spent on first attempt | stack_ops |
| Slow app download, "Failed to fetch" | run and deploy | shared relay, no resume | stack_ops |
| "error" with no reason on import | React and API | server error text swallowed | stack_react |
| 500 on null bytes, tasks capped at 500 | API | no input guard; fixed page limit with no paging | stack_node_api |
| Empty sync folder deletes files; re-read deletes tables | data | no empty-source guard; cascade delete | stack_data |
