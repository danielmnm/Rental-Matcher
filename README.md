# Rental Matcher

A Chrome extension and a small local helper that read rental listings from Israel's listing sites and rank them against
**your** preferences, including how long it takes to get from each flat to the places you go. Every listing that matches ends
up on one card per apartment, with the facts the listing gives, a match range, and a link back to every site it's posted on.

The reading, matching and scoring run on your own computer. There is no account and no server behind it, and your preferences and
results are stored only there. Searching and working out travel times does contact outside services: see
[What leaves your computer](#what-leaves-your-computer).

**Status (Dec 2026):** Phases 0 to 3 of the roadmap are closed, the first Phase 5 checks are in, and Phase 4 (what changed since the
last pull) is next. From a fresh clone, over 400 Python tests and 78 browser tests pass; about 150 and 10 more
are skipped because they need listing samples that aren't published ([Tests](#tests)).
The decisions behind it are in [docs/decisions](docs/decisions/).

## What it does differently

- **Commute search.** Pick the places that matter (work, a partner's place, a university), how you get there (walk, bike,
  e-bike, car at typical traffic) and the most you'll travel. Bike and walking times come from real routes; car times come from
  TomTom's typical traffic with your own free key, shown for both a usual hour and rush hour. Without a key a drive is a rough
  estimate, marked as one; it hides a listing only when the drive would pass your must-have limit even with no traffic. Public
  transport isn't supported yet.
- **Ranked by what matters to you.** Each preference gets an importance from 1 to 10. A 10 is a dealbreaker: past your limit, the
  listing is hidden. Anything else still shows, scored lower, with the reason on the card, unless you give it a hard
  outer limit. Listings with no photos are hidden by default; setup can turn that off.
- **One apartment, one card.** The same flat posted on Yad2, Komo and Madlan is shown once when the addresses match, with every link and
  the cheapest rent. Wrongly merging two flats is the mistake to avoid (0 wrong in 557 checked), so the address is checked first.
  When the sites disagree on a fact, the card shows the range and says so.
- **It says when it isn't sure.** A fact the listing leaves open is "check this" on the card, with the words to look at. It never
  guesses a fact into a reason to hide a listing. A rent far below the city's usual price per room, or a text that contradicts the
  site's own form, is flagged the same way.

## Sites

| Site | How it's read |
|---|---|
| Yad2 | The extension runs your saved searches in a Yad2 tab at a polite pace and opens only the listings that could match. If Yad2 shows its bot check, the pull stops and you solve it; nothing is forced. A few cities (Ma'ale Adumim, Ariel) are served on Yad2's separate site, yad-il.co.il, and are read there; if that fails, the panel says so. |
| Komo | Its first results page for each city and the listing pages, which Komo serves to anyone. |
| Madlan | Only pages you open yourself. Madlan blocks automated reading quickly (in a Nov 2026 sample, after one or two pages), so the extension never makes a request to it on its own. |
| Facebook | Only posts you choose: select a post's text, right-click, "Keep this rental post". No script runs on Facebook. |
| The Finder | Not read ([decision 0003](docs/decisions/0003-the-finder.md)): a paid alert service whose cards have no link to the original post. |

## How it works

```mermaid
flowchart LR
  subgraph Browser["Chrome extension (browser/)"]
    P[Pull: search pages and listing pages] --> C[Cards, map and side panel]
  end
  subgraph Helper["Local helper (rental_matcher/)"]
    A[Site adapters: one schema] --> R[Reading rules: the description]
    R --> D[Duplicates: one card per flat]
    D --> M[Commute times]
    M --> S[Scoring: your preferences]
  end
  P -- "rows and listings" --> A
  S -- "ranked results" --> C
```

1. **Adapters** turn each site's own data (its form fields, ticked boxes, the poster's text) into one record: a `Listing` with
   plain facts (rent, rooms, size, floor) and open-ended `Signal`s for everything read from text. A signal carries how sure it
   is: confirmed, unconfirmed, conflicting or unknown. A new preference adds a signal; the schema doesn't change.
2. **Reading rules** read the description: parking and whose it is, a safe room, an elevator, a balcony, air conditioning,
   furniture, whether it's a room in a shared flat, the apartment type, broker and fees. When the text and the site's form
   disagree, the text wins; a different room count or floor is flagged, not overruled.
3. **Duplicates** are matched by address first, then rooms, floor, size and rent.
4. **Commute** times come per listing pin: public routing (OSRM) for bike and walking, TomTom typical
   traffic for a car (OSRM without traffic, as an estimate, when there's no key).
5. **Scoring** turns your preferences into hidden or shown, a match range, and the checks and flags on each card.

The extension starts the helper through Chrome's native messaging, so there is nothing to run before a search and no open port. The
helper keeps no listings between requests, reads your preferences file fresh each time, and saves only that file and its backups. The same helper can be run by hand as a small
HTTP server for development (`python -m rental_matcher.server`); it then listens on 127.0.0.1 only and refuses requests from web pages.

## What leaves your computer

Nothing is sent to the author. These services are contacted, and each sees the request and your IP address, as any website does:

| Service | What it gets | When |
|---|---|---|
| Yad2 (and yad-il.co.il), Komo | The cities, neighborhoods and rent limits you search, the listings being read, and their photos. Yad2 requests run in your Yad2 tab, so they carry its cookies (and your login, if you're signed in); page reads from Komo and yad-il.co.il don't | Setup (choosing cities and neighborhoods) and pulls; photos when a card is shown or you share a list |
| Madlan | Photo requests only; pages are ones you opened yourself | When a card is shown or you share a list |
| Routing server run by FOSSGIS (`routing.openstreetmap.de`) | The coordinates of **your commute place** and of the listings | During a pull, if you set a commute; a route already looked up isn't asked again |
| TomTom | Your commute place and the listings' coordinates for car trips; the addresses you type in setup | Only if you add your own TomTom key |
| OpenStreetMap's address search (Nominatim) | The addresses you type in setup | Setup, without a TomTom key or if TomTom refuses it |
| OpenStreetMap France | Which part of the map is on screen | When the neighborhood map is open |

Listings aren't sent to any AI service. Gemini is used only by the offline evaluation script, which you would have to run yourself.

## Rules first, AI as the checker

At search time listings are read by deterministic rules (`rental_matcher/extraction/rules.py`), not by a language model. That is
a deliberate choice:

- **The rules are measured against error budgets set in advance**, below. A model would need the same measurement, and it costs
  money per listing, takes seconds instead of milliseconds, and can answer differently on the same text.
- **The project's constraint is no running cost.** A search reads hundreds of listings; the rules read them for free on the
  user's own computer.
- **The model was measured the same way, as a second reader.** Gemini (free tier) read the same held-out batches, alone and
  combined with the rules (`run_gemini_test.py`, Oct 2026). Alone it made more confident mistakes than the rules; combined, it
  read much of what the rules left open. The merge (`extraction/`) is built so a model's answer can never loosen a rule: when
  the two disagree, the card shows "check this" instead of choosing. Today the combined path runs in the offline evaluation;
  the extension reads with the rules alone.

Where a model would add something rules can't (reading photos, asking a poster a question), it is planned work, not hidden work.

## How accuracy is measured

The question is never "does the reader get most things right" but "can a reading mistake hide a good flat or rank a bad one".

- **Held-out batches only.** The rules are frozen with a git tag before a batch is fetched (those tags are in the private history from
  before this repo was published); nothing is fitted on a batch before
  it is measured, and the frozen run is committed before any label exists.
- **Two blind labelers** read every listing; the second starts only after the first one's answers are hashed and moved away.
  The owner's rulings on cases they read differently are written down with the labels, which stay local because they hold third parties' listings.
- **The card is graded, not the reader alone:** the site's own fields and the text together, the way the extension shows it.
- **Budgets are set before measuring, by consequence** ([decision 0001](docs/decisions/0001-phase-2-exit-bar.md)): no listing
  hidden by a misreading; at most 0.5% wrong on facts that can hide or rank a listing; at most 3% on furniture, which can't hide
  anything. They are judged on batches pooled together with a 95% interval
  ([decision 0002](docs/decisions/0002-closing-phase-2.md)).
- **Every result is pinned in a test as measured**, and every misreading found becomes a permanent test: 601 lessons and 7,588
  facts that must stay read right.

| What | Sample | Result | Verdict |
|---|---|---|---|
| Yad2 card | Fresh batch 14, 274 listings | 1 hidden as measured, 0 after the owner's parking ruling; 3 of 1,795 wrong on facts that can hide or rank (0.17%); furniture 4.0% (budget 3%) | Hide-or-rank error budget met; hidden and furniture missed as measured ([decision 0002](docs/decisions/0002-closing-phase-2.md)) |
| Komo card | 4 fresh batches, 1,020 listings | 0 hidden in the latest batch; 0.35% to 0.62% wrong on facts that can hide or rank | Under 0.5% not shown: a known limitation |
| Duplicates | 3 fresh samples, 557 joins | 0 wrong joins (upper bound 0.68%); about 90% of real twins joined | Met (budgets: 1% wrong, 80% found) |
| Madlan amenities | 41 pages | 166 of 166 facts the pages showed on the card, after its field names were fixed on these pages | In-sample only |

## Running it

Windows, with Python 3.10+ and Chrome:

1. Run `install.bat` once. It installs the two Python dependencies and registers the helper with Chrome for your user only.
2. In Chrome, open `chrome://extensions`, turn on Developer mode, and load the `browser/` folder with "Load unpacked".
3. Open the extension's setup: pick the cities or neighborhoods, the places you commute to, and how much each preference matters.
4. Open the side panel and press **Find listings**, or open a Madlan or Komo page you're interested in.

## Tests

```
pip install -r requirements.txt pytest
python -m pytest
cd browser && node --test
```

| | From a fresh clone | Skipped |
|---|---|---|
| Python | 409 pass (405 without Playwright) | 154 (155 without) |
| Browser (JavaScript) | 78 pass | 10 |

Four of the Python tests load the extension in a real Chromium and need Playwright (`pip install playwright`, then
`python -m playwright install chromium`); without it they are skipped too. GitHub Actions runs both suites on every push.

- **What runs everywhere:** the schema and its migrations, scoring (including properties checked over randomly generated listings and
  preferences), costs, who listed a flat, merging a model's answers, the sanity checks, the pull logic and the cards' data.
- **What is skipped:** the tests that replay real listings, which hold third parties' contact details. They include the accuracy
  figures above and most of the direct tests of duplicates, commute times and the helper's requests, so those parts are thinly
  covered in a fresh clone.
- **The full suite** passed at v1.68 (813 Python and 83 browser tests, Nov 2026). File names and examples were then changed for
  publication, so a few of the sample-based tests no longer match and still have to be repaired. One of them points at a known gap:
  the offline evaluation drops furniture claims written in English. The extension reads them.

## The repo

```
browser/            the Chrome extension: pulls, cards, setup, the side panel and map
rental_matcher/
  schema.py         the Listing / Signal model (Pydantic v2), versioned with migrations
  adapters/         Yad2, Komo, Madlan and Facebook data -> Listing; rules every site must share
  extraction/       the reading rules, the question set, the scorer and the merge with a model's answers
  sources.py        one apartment across sites
  sanity.py         checks for a suspicious price per room, or a text that contradicts the form
  commute.py        commute times (routes, typical traffic)
  scoring.py        preferences -> hidden or shown, match range, checks
  server.py         the local helper the extension talks to
tests/              the Python tests; the labeled batches stay local (they hold third parties' listings)
docs/decisions/     why the big calls were made, including those made after a result missed its target
```

## Known limitations

- **Komo's ranking accuracy** isn't shown to meet its budget (0.35% to 0.62% against 0.5%); more fresh batches would narrow it.
- **Madlan** is measured on 41 pages, and only in-sample for its amenity facts.
- **Furniture** is read leniently: a missing item counts as partial, and its errors can't hide a listing.
- **Commute times** depend on a free public routing server meant for light use. It suits personal use, not many users at once.
- **Only used on Windows so far.** `install.bat` is Windows only; `python -m rental_matcher.install --deps` is written for macOS and
  Linux too, but hasn't been tried there.
- **Facebook** posts are read with the same rules but haven't been measured on real posts.

## Why it exists

It's an AI-engineering portfolio project, built to show how a system that reads messy human text can be made trustworthy:
a schema designed before anything was built on it, a deterministic core, measurement before claims, and every limitation
written down. It was validated on a real apartment search in the Tel Aviv area.
