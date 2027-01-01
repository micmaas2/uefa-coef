# UEFA-coëfficiënt tracker (PoC)

Drie lagen: **data → rekenkern → UI**. De UI (eerst Scriptable-widget, later SwiftUI)
leest alleen `stand.json`; de rekenkern weet niets van de UI.

```
uefa_coef/rules.py    UEFA-puntenregels (2/1/0, halvering voorrondes, bonustabel, afkappen op 3 dec.)
uefa_coef/fetch.py    haalt uitslagen + live scores (ESPN-scorebord, geen key) → data/matches.json
uefa_coef/engine.py   snapshot + delta → stand.json (confirmed + projected, venster NL ±2, live-lijst)
data/baseline.json    UEFA-snapshot 15-10-2026 (4 vorige seizoenen + lopend seizoen, #clubs)
data/clubs.json       clubnaam (zoals de feed hem spelt) → land; onbekende clubs komen in data/unmapped.json
data/standings.json   eindstand van de groepsfase per toernooi, zodra die compleet is (auto-beheerd)
data/matches.json     wedstrijden sinds de snapshot, status pre | live | final (auto-beheerd)
widget/UEFA_Coefficient.js   Scriptable-widget: tabel NL ±2, live-delta, ● LIVE
.github/workflows/update.yml  zelfstartende job: polt elke 2 min tijdens wedstrijden, slaapt tot de volgende aftrap
```

## Draaien
```
python3 -m unittest discover -s tests -t .   # tests, ook op GitHub bij elke pull request
ruff check .                                 # codecontrole, ook op GitHub
python3 -m uefa_coef.fetch       # maanden ophalen die nog kunnen veranderen (of: fetch 202610 202611)
python3 -m uefa_coef.engine      # schrijft stand.json, print venster NL ±2
```
Live: een wedstrijd met status `live` telt mee in `projected` op basis van de huidige stand,
`total` bevat alleen afgelopen wedstrijden. `week_delta` en `rank_change` zijn t.o.v. de stand aan het
begin van de ISO-week (ma 0:00 Europe/Amsterdam) — één Europese speelronde = één week; de widget
toont die delta per land en ▲/▼ bij een rangwissel.

De ronde komt uit de feed. Correctie: zet in matches.json `"stage": "PO", "stage_override": true`; fetch bewaart dat.
Strafschoppen tellen niet mee: de stand na verlenging bepaalt winst of gelijkspel.

**Bonuspunten** worden toegevoegd zoals UEFA dat doet: voor de eindplek in de groepsfase zodra die compleet is (plek 1–8
krijgt dan ook meteen de bonus voor de achtste finale), en daarna per knock-outronde die een club haalt.
Gecontroleerd op 29-12-2026: alle 12 landen gelijk aan UEFA's stand van 17-12-2026 (`tests/test_engine.py`).

## Na een wijziging
Er hoeft niets gestart te worden: de lopende job haalt nieuwe code zelf op, en een gewijzigde `update.yml` geldt vanaf de
volgende run (hooguit zo'n 6 uur later). Sneller: op GitHub Actions → *Update stand.json* → *Run workflow*.

## Pushmeldingen (ntfy)
`uefa_coef/notify.py` vergelijkt de stand vóór en na elke run en stuurt via ntfy.sh een melding
bij aftrap, goal, eindsignaal en rangwissel van NL. Topic staat in GitHub-secret `NTFY_TOPIC`.
Test: `NTFY_TOPIC=<topic> python3 -m uefa_coef.notify oud.json nieuw.json`.

## Widget
1. Host `stand.json` ergens met een https-URL (GitHub raw, thuisserver, S3 …).
2. Scriptable → nieuw script → plak `widget/UEFA_Coefficient.js`.
3. Homescreen-widget (small/medium) → Script = dit script, **Parameter = URL van stand.json**.
Widget cachet de laatste goede versie en toont ⚠︎ als de fetch mislukt.

## Bekende beperkingen / TODO
- Baseline bevat top-12 landen; rest aanvullen uit uefa.com als je volledige stand wilt.
- clubs.json dekt de 12 gevolgde landen; alle overige namen in `data/unmapped.json` zijn van landen
  buiten de top-12 en mogen genegeerd worden. Nieuwe spelling van een gevolgde club → toevoegen.
- ESPN-feed is onofficieel; bij wijziging van het JSON-formaat breekt fetch.py (engine en widget niet).
- iOS bepaalt zelf hoe vaak een widget ververst (vaak 15–30 min, soms langer). Echt live op je
  scherm = Live Activity / Dynamic Island, en dat is precies waar de SwiftUI-stap voor is.
- Daarna: SwiftUI-app + WidgetKit op dezelfde `stand.json` (Codable-struct is 1-op-1 het JSON-schema).
