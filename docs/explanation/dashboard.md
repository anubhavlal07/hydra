# The dashboard

How the dashboard behaves, what it reports, and why it is designed that way.

## Platform

A static Next.js export that runs on any static host, installable as a PWA.

- The service worker caches the app shell and **never** an API response.
- When the resolver is down, a phone using Hydra for DNS cannot resolve `dns.example.com`. The cached shell lets the dashboard open during an outage and say so. Cached quota figures would be actively misleading at exactly that moment.
- Updates show a "Refresh" prompt instead of applying silently.

## Design system

One design system serves seven sections on a desktop and five destinations on a phone.

| Layer | Implementation |
|---|---|
| Tokens | Colour, type, spacing, radius, elevation and motion as CSS custom properties on `:root` in `app/globals.css` |
| Utilities | Tailwind v4 reads the same properties through `@theme inline`, so a utility class and a raw `var(--hy-…)` cannot disagree |
| Components | shadcn/ui (Radix primitives with Tailwind classes) in `components/ui/`, as source in this repo rather than a dependency, so a table's button is the login screen's button |

The dark override is declared twice: under `prefers-color-scheme` guarded by `:not([data-theme="light"])`, and under `[data-theme="dark"]`. The toggle therefore wins over the OS setting in both directions.

### Pure black

Pure black is a modifier on dark, not a third theme. A `#000000` pixel on an AMOLED screen is unlit, so the page costs less battery and the contrast is as deep as the panel goes.

A third pair of CSS blocks behind `[data-black="true"]` overrides only what a pure-black panel needs:

- `--hy-bg` becomes `#000000`, and surfaces become the few values just above it.
- Borders go up a step, so a card keeps an edge once the page behind stops separating it.
- The foreground is a shade off white, because white on true black smears on OLED as the eye moves.

Every token it does not declare keeps its dark value, so the two cannot drift apart.

A phone that follows the system between light and dark wants pure black at night too, which a single `Light / Dark / Black / Match system` list cannot express. So `lib/theme.ts` keeps two preferences:

| Key | Holds |
|---|---|
| `hydra-theme` | Light or dark; cleared to match the system |
| `hydra-black` | Pure black, applied as `<html data-black="true">` |

Pure black takes effect in whichever dark you land in and lies dormant under light.

- `#more/theme` offers it as a switch under the three choices.
- The command palette carries it, for desktops with no **More** tab.
- The **More** row reads `Match system · black`, so the state is visible without opening the screen.

The inline bootstrap in `app/layout.tsx` sets both attributes before first paint and inserts its own `theme-color` meta ahead of the ones Next renders. Browsers take the first matching tag in tree order, and mutating Next's tag leaves a duplicate at hydration. `lib/chrome.ts` holds the three browser-chrome colours, so that meta and the viewport cannot disagree.

### Theme control on a phone

Theme is a value-and-chevron row opening Light / Dark / Match system, not the desktop toggle, because a value implies a choice. `lib/theme.ts` supports clearing the preference back to the OS setting, and both places read one store.

### Fonts

Fonts are self-hosted. The Content-Security-Policy in `netlify.toml` allows scripts and styles only from the dashboard itself (plus inline), and connections only to itself and the resolver API, which rules out font CDNs. `next/font` downloads Inter and JetBrains Mono at build time and serves them from `/_next/static/media`, so the header needs no exception.

| Font | Used for |
|---|---|
| Inter | Everything, including large figures |
| JetBrains Mono | Domains, tokens, paths and timestamps, which is why the log is readable at a glance |

## Phone layout

Below 760px the dashboard is a settings app, not a shrunken desktop.

The layout primitive is the grouped inset list, not the card:

- A rounded container of rows, with a small uppercase heading outside and above it.
- Any explanation is footer text below it, or behind an info tip.
- Each row carries one idea: a title, the value or state on a second line, and one trailing control (a value and chevron, a switch, or a badge; never a switch and a chevron together).
- Separators start at the text, and the last row has none.
- Rows are 48px tall for one line and 60px for two, so nothing is under the 44px target floor.

### Drill-down instead of folding

Each tab opens on what is worth a glance and puts the rest one screen away with a back control. Depth costs a tap instead of a scroll, and a subscreen's title matches the row that opened it.

This replaced collapsible sections. Their rotating chevron promised a drill-down but behaved as an accordion, and opening two sections left you three to four screens deep with the tapped item scrolled out from under you.

| Tab | Content |
|---|---|
| Overview | The pooled allowance as one figure and meter; rows for Most queried, Most blocked and Resolver internals |
| Devices | One row per device, with its addresses, rules, block mode and traffic behind it |
| Rules | Switch rows with `same everywhere` or `differs — 2 of 3` beneath each |

- The two rankings are rows showing their leader, such as `ads.example.com · 9,000 queries`. Twenty bars is two screens of scrolling, and the leader is what you wanted at a glance.
- AdGuard blocklists are one list, not one group per account. Lists are meant to be identical everywhere, so a per-account breakdown implies a choice that is not offered. A list that is not everywhere says so on its own line (`missing from beta`, with `2 of 3`).
- Text input opens a `Dialog`, which is a bottom sheet below 760px. The two rule editors are the exception: each is its own subscreen, with Save in the header rather than under a textarea.

### Desktop and tablet

At 761px and up, pages render a separate desktop tree, chosen by `useIsPhone()`, with data loading shared above the split. The desktop assertions in `dashboard/test/` hold that behaviour in place.

## Navigation

| Screen | Destinations |
|---|---|
| Desktop sidebar | Overview, Accounts, Query log, Devices, Rules, Audit, Tools; Theme and Sign out at the bottom |
| Phone bottom bar | Overview, Devices, Log, Rules, More |

Seven equal buttons on a 360px screen are about 51px each with 10px labels, below the 44px target floor and every other type size in the app. Five give about 72px each and 12px labels. A sidebar has the room, and a pointer does not need 44px.

**More** holds Accounts, Audit, Tools, Theme and Sign out. Theme and Sign out used to be two unlabelled icon buttons in the phone header on every screen.

- Accounts, Audit and Tools keep their own top-level hashes instead of `#more/…` aliases, so there is no second route to keep in step. More links to `#accounts`, the bar highlights **More** while you are there, and back returns to `#more`.
- More's header block shows a plain status badge, not a second status strip, since the app header already shows that pill on every screen.
- An `attention` row is tappable only when its text names something with a screen. The resolver sends free prose, so the mapping is by keyword. A reason that matches nothing is still a row, just not a link.

### Hash routes and going back

Subscreens are hash routes (`#devices/laptop`, `#rules/custom`, `#more/theme`), so the static export needs no server route, and the browser back button, Android back gesture and iOS edge swipe pop a subscreen instead of leaving the app.

- `lib/nav.ts` parses the hash into `{ section, path }`. Pages read their slice through `useSection`, so a page works the same alone in a test as inside the shell.
- Back prefers `history.back()` and otherwise replaces the hash with the parent, so a deep link lands somewhere sensible.
- The shell records the scroll offset of the route it leaves and restores it on a genuine pop: the same section with a shorter path, or Accounts, Audit or Tools returning to More. Everything else goes to the top, because switching tab is not going back.
- Browser scroll restoration is off so the two do not fight, and the restore runs in a layout effect, before paint, to avoid a visible jump.
- Desktop meets neither condition: it has no subscreens and never routes to More.

## Query log

The log is the page you open to read rows, so it pages at 25. On a phone a row is two lines, the domain in mono then `time · device · answered by`, with a result badge. Type, latency and the Block action are one tap away in the domain sheet, instead of eight columns scrolling sideways at 11px.

**Device filter.** The list comes from the registry, never from the rows on screen. Rows are already narrowed to the selected device, so deriving the list from them emptied it of every other device, and a device quiet for 600 queries vanished entirely. The registry also supplies names ("Work Laptop" rather than `laptop`) and separates registered devices from ones only the traffic has seen, such as `anonymous` or a deleted device still in the buffer. History uses the same list.

**Result filter.** Live and History both filter by result. On Live it is a server-side filter over the whole 600-query buffer, so "blocked" means every blocked query the instance still remembers. On the AdGuard tab it narrows the entries already fetched, because that log is paged per account.

**Hidden domains.** `HYDRA_LOG_HIDDEN_DOMAINS` keeps a domain and everything under it out of the logs, and defaults to the host of `HYDRA_PUBLIC_API_BASE`. The dashboard polls its API every five seconds from a device that may itself use Hydra, so that host would otherwise be by far the most-queried name. It is hidden from logs only: those queries are real, spend allowance and count in every total, meter and chart.

## Controls

### Select

The device filter is a Radix `Select`, not a native one. A native menu is painted by the browser outside the page, with no palette, width or rounding, and anchored to the screen, so under device emulation it lands elsewhere on the desktop.

- The menu is portalled, positioned against the measured trigger with collision padding, at least as wide as the trigger (`--radix-select-trigger-width`), and marked up as `combobox` + `listbox` + `option`.
- Focus moves to the highlighted row rather than staying on the trigger with `aria-activedescendant`. Both are listbox patterns screen readers expect, and this one comes with dismissal, typeahead and scroll locking already correct.
- Radix rejects `""` as an item value, so "All devices" is carried as a sentinel and decoded on the way out.
- The lookup tool's record type uses the same control.

### Scrollbars

The app draws one scrollbar style everywhere. The platform's is outside CSS's reach (on Windows, a thick always-on bar with arrows) and cannot fade.

| Where | Component | Behaviour |
|---|---|---|
| Inside a surface | `Scroller` (Radix `ScrollArea`) | Hides the native bar; fades in while scrolled or pointed at, out about a second later; draggable |
| The page | `WindowScrollbar` (hand-written) | Draws the same thumb fixed over the viewport; absent on a coarse pointer |

Only the painting is replaced. Wheel, trackpad momentum, touch and keyboard stay the browser's. The page is not wrapped because that would take scrolling off the document, which the sticky header and the phone's collapsing address bar depend on. On touch screens a draggable thumb is something to catch a thumb on.

Device tokens wrap instead of scrolling: the distinguishing part is at the end, which a scrollbar hid and an ellipsis would cut.

## Charts

Charts are SVG, themed from the same CSS properties.

- At most two series (queries and blocked) in the categorical colour slots, 2px lines over a 10% wash, hairline solid gridlines.
- A crosshair snaps to the nearest point, and the tooltip lists every series at that x.
- The plot takes focus, so arrow keys read the same values the pointer does.
- Each trend has a **Table** toggle that swaps the chart for numbers, so figures are reachable without hovering.
- A ranking uses one hue for all its bars, never a ramp: length already encodes the value.

## What it reports

### Live state, not boot configuration

Every count comes from live state. `health.accounts` is the number of accounts being pooled now, not the length of `HYDRA_ADGUARD_ACCOUNTS`: accounts are added and removed at runtime, so an environment count would disagree with the account list. The startup log line counts the account store for the same reason.

### Lists and limits come from the payload

Where the resolver already sends a list or number, the dashboard renders it instead of keeping a copy. A hardcoded copy goes stale silently: the off-state safe-search sentence still named four engines after `pixiv` became the fifth.

| Field | Drives |
|---|---|
| `device.safe_search_covers` | Engines safe search covers, whether the switch is on or off |
| `device.clients` | Setup instructions, so a new client appears without a dashboard release |
| `tokens.scopes` | Machine-token scopes |
| `policy.rules_max` | Rule counter, the "AdGuard allows N rules per account" line and the disabled Save button; the same value the request validator enforces |
| `recent.capacity` | The live buffer size in the empty-state sentence. History never reads that buffer, so it quotes no size |
| `quota.headroom_days` | Days of headroom, computed once in `watch.days_of_headroom` |

The dashboard once computed headroom itself, dividing by the browser's local day of month while the resolver divides by elapsed UTC days with a floor, so the headline and the resolver's "about N days of allowance left" warning could disagree, worst early in a month.

### Resolver figures

| Source | Shown as |
|---|---|
| Cache `live`/`stale` split and `stale_hits` | Entry split, and a **Served stale** figure on Overview: an answer from an expired entry did not spend allowance |
| `prefetch.warmed` | Beside the prefetch count, since warming from persisted domain counts and renewing before expiry do the same job at different moments |
| `/api/health` | The **Resolver internals** panel |
| Query-log `upstream` string | Shown as given, so `stale (upstream)`, `stale (budget)` and `device budget` need no list in the UI |

**Resolver internals** covers:

- Certificate watch, which reloads TLS in place instead of restarting
- Cache persistence, the answer cache that survives a restart
- In-flight coalescing, which answers identical queries once
- Hydra blocklists, rebind guard and CNAME uncloaking
- The per-device budget; per-device rows are on each device's own card, not a pool-wide table
- The DoT and DoQ listeners. DoQ reads "not reported by this resolver yet" if `health.doq` is absent

A panel that appears when the API provides the data is honest; one that pretends an endpoint exists is not.

### Nothing is listed twice on one screen

A second view of the same entities looks like more information but is the same information a scroll apart, free to disagree. So:

- Accounts carries remaining allowance and traffic share on each account, with no separate "Pooled totals" table.
- The Custom rules sync state is a badge on the editor, not also a row in the agreement table.
- A Tools index that repeated More's list, and an Upstreams screen that repeated Accounts, were removed.
- Overview's upstream table went, because every column was on the account's own card. The one missing figure, how far behind the pack an account is, moved there. Overview keeps the balancing sentence, which is about the pool.

## API closedness

- No published OpenAPI schema (unless `HYDRA_DOCS` is set).
- The public `/api/health` returns two fields, `status` and `uptime_s`. Detail needs a session.
- Login is rate limited: 6 failures lock an address out for 15 minutes, with a global backstop of 40 failures in 15 minutes.
- HSTS and a restrictive CSP.

`tests/test_security.py` checks that every route in the session, dashboard, ops, setup and blocklists routers carries a read, write, metrics or session guard, or is named in a short list of endpoints public on purpose. It is a static check over the routers, not a probe of the running app, so that a new unguarded route in them fails the build. See the [API reference](../reference/api.md).

## Motion and gestures

### Motion

One easing and three durations, all optional.

- Sections and subscreens arrive from the side they were reached from, figures count up and then ease between values as polling replaces them, chart lines draw through `pathLength={1}`, and rows stagger in on a page turn (keyed on the page, so a poll does not restart them).
- Sections change through the View Transitions API, the only way to animate the section being left: React has unmounted it before any CSS could run, while a view transition holds a picture of the old page. The outgoing half gets a little over half the incoming duration, because equal durations read as a double image.
- Pushing a subscreen uses the same machinery. `data-nav="forward|back"` on `<html>` tells the keyframes which way to travel, so popping runs the push in reverse.
- `prefers-reduced-motion` drops every duration to nothing in one CSS rule. `lib/motion.ts` covers what CSS cannot: no view transition starts, counters render their final value on the first frame and scrolling jumps.

### Swiping

On a phone, sections can be swiped between, and a swipe inside one goes back.

- The gesture is read only when the finger lifts, so it never competes for a scroll.
- It stands aside when it begins inside anything that scrolls sideways, such as a wide table or a device's URL field.
- It needs 64px of travel and twice as much sideways as vertical.
- At the top of a tab it moves along the five bar destinations. Inside a subscreen, or on one of the three sections under More, a rightward swipe pops to the parent and a leftward one does nothing.

### On-screen keyboard

A phone keyboard covers the tab bar and bottom sheets, so it is treated as chrome, not a resize.

- `interactive-widget=resizes-content` fixes Android by shrinking the layout viewport. Safari shrinks only the visual viewport, so a second mechanism is needed.
- `lib/keyboard.ts` sets `<html data-keyboard>` from focus, the one signal both platforms agree on, and publishes the overlap as `--hy-keyboard` from `visualViewport`.
- While set, below 760px only: the tab bar slides out, a bottom sheet sits on `bottom: var(--hy-keyboard)` with a matching `max-height` and its own scrollbar, a textarea is capped to what is left, and `scroll-padding-bottom` keeps the caret off the keyboard.

### Theme wipe and progress bar

- A theme change expands as a circle from the switch that was pressed. It needs the page in one snapshot, so per-section transition names stand down while it runs. The pure-black switch uses the same wipe.
- The progress bar waits 400ms before appearing. The dashboard polls every few seconds, so a bar on every request would only say the page is alive.

## Tests

Run these from `dashboard/`:

| Command | Does |
|---|---|
| `npm run dev` | Development server on port 3200 |
| `npm run lint` | ESLint |
| `npm run test` | Test suite |
| `npm run build` | Static build; must produce `out/` |

Anything that needs a server at runtime is out of bounds.

### Dashboard tests

vitest with jsdom and testing-library, written against behaviour rather than markup.

- `test/media.ts` fakes `matchMedia`. Every phone assertion turns on `phoneWidth()`, which matches the one breakpoint, `(max-width: 760px)`, plus reduced motion, so no phone test waits on an animation.
- `test/api-mock.ts` stubs `fetch` rather than the API module, so `lib/api.ts` is exercised too.
- `test/section.test.tsx` once asserted folding; it now asserts there is none and that the chevron pushes a screen.

| Area | Asserted |
|---|---|
| Navigation | Five bottom-bar destinations on a phone, seven sidebar entries on desktop; a drill-down row pushes a subscreen, back returns, and the hash follows both ways |
| Rows and forms | Group rows carry a `min-h-12` floor and never show a switch and chevron together; a phone form opens in a sheet, the same form stays inline on desktop |
| Sections | Each renders its data and its empty state at phone width; errors, partial-failure notes and loud warnings stay present |
| Log | The device list survives selecting a device |
| Motion and controls | `prefers-reduced-motion` shows counters at final value on the first frame; the select keeps its keyboard and ARIA contract; `KeyValue` stacks; `WindowScrollbar` is absent on a coarse pointer |
| Pure black | The palette and browser chrome colour are pinned, remembered while light is pinned, and named on the Theme row |
| Blocklists | **AdGuard blocklists** and **Hydra blocklists** are named apart on both layouts; a Hydra list's row and editor show data, empty state and error; its switch writes at once and reverts if refused; delete asks first on both layouts; a save that starts a fetch shows `fetching…` until it lands; a `blocklist … → …` label reads well in the table and on a phone row |
| Domain sheet | Opens from a desktop domain cell and from a phone row with that row's device first; reads `?domain=` on first render and drops it on close; lists each device's deciding layer; never asks the resolver to resolve; blocks on one device through the entry route then reads the domain again; still blocks everywhere through `changeRule`; renders error and partial notes; keeps every row, Everywhere and Close at the 44px floor; opens with focus on no write |
| Formatting | Helpers round and abbreviate as the tables assume |

### Python tests behind these screens

| File | Pins |
|---|---|
| `tests/test_rule_groups.py` | Schedule logic: a window within one day; one wrapping midnight that only spills from a selected day; days narrowing an all-day window; a schedule composing with a device's own rules rather than replacing them |
| `test_blocklist_parsing.py`, `test_blocklists.py`, `test_blocklist_resolver.py`, `test_blocklist_api.py` | See the list below |
| `test_decide.py`, `test_domain_api.py` | `decide()` precedence and byte-identical answers; a peek that leaves LRU order and counters alone; a domain sheet touching neither pool nor AdGuard; entry routes that block, allow and clear without disturbing other fields, with two concurrent writes both landing |

The blocklist tests pin:

- Each format, and what is skipped and counted
- A failed download, HTTP error, oversized body and zero-name parse all keeping the previous set
- A list refused whole at the names ceiling
- Startup with the registry down enforcing from disk; an empty registry read removing every list
- The SSRF guard refusing loopback, private, link-local and metadata addresses, and a redirect to one
- Tags matching the schedule rule
- Device and schedule `@@` and a list's `allow` winning in that order
- A paused device never blocked by a list
- A listed name never charged to the budget and never reaching the pool; first-seen noting it
- Prefetch and warm skipping only what an untagged list covers
- Bounded `/metrics` and the 50 µs bound

### Lint rules

ESLint runs `next/core-web-vitals` and `next/typescript`. Three `eslint-plugin-react-hooks` v7 rules, `set-state-in-effect`, `refs` and `immutability`, are off. They are React Compiler lints that flag the latest-callback ref in `useApi` and every timer-driven `setState` in an effect, both deliberate here.
