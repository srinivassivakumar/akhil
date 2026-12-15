# Stack skill: React front end

Use when a screen looks wrong, a control does nothing, or a result does not update. Name the layer first: "React screen", then read the component.

## Checks the tester runs on every screen
- Every button, bar, row and link must do something visible: a page change, a request, or a message. A click with no effect is a bug (dead chart bar).
- Change every selector, slider and date, then require the dependent table or number to change (stale "What if" selector). Change it back and require the original result.
- Each screen needs four states: loading, empty, error, full. Open it with no data, with data that fails, and with a lot of data.
- Type into every input: empty, spaces, very long, emoji, wrong format. The page must show a clear message and keep what was typed.
- Resize the window and change display scale. Nothing may overlap, clip or sit off-line (button level with its inputs; "Asha RaoCEO" run together).
- Read all visible text for `undefined`, `null`, `NaN`, bare unit letters, repeated words.

## Where React bugs usually come from (for the fixer)
- Stale result: a value is copied into `useState` once and never updated when its source changes. Derive it during render, or list the source in the `useEffect` dependency array.
- Dead control: the handler (`onClick`) is missing, is attached to the wrong element (an SVG `<g>` instead of the bar), or an overlay element covers the target (check `pointer-events`).
- Wrong data after switching: state is not reset when the selected item changes. Give the component a `key` of the item id, or reset in the effect.
- Lists: missing or index-based `key` makes rows show the wrong data after sorting.
- Async: two requests race and the older one wins. Ignore results from a request that is no longer current (abort controller or a request counter).
- Layout: a flex or grid row with items of different heights needs `align-items` or an `align-self` helper class for the button; test at more than one width.
- Text: build number labels in one formatter (Thousands, Lakhs, Crores) so every chart and table agrees.
- Do not hide a failure: every `catch` must show the user a message that says what failed and what to do.

## Evidence the fixer must leave
A failing check or test that names the symptom, the one-line cause, and the component file changed.
