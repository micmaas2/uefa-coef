# uefa-coef

UEFA country coefficient tracker: GitHub Actions fetches results and writes `stand.json`; a Scriptable widget on the phone reads it. Explanation: `README.md`.

- **Public repo**: no personal data, tokens or private links. The ntfy topic is the GitHub secret `NTFY_TOPIC`. Commit with the noreply address.
- There is only `main`, because the bot commits results to it all day. Changes go through a feature branch and a pull request into `main`; never commit to `main` by hand.
- Files written by the bot: `stand.json`, `data/matches.json`, `data/unmapped.json`, `data/standings.json`. Leave them out of pull requests.
- The phone reads `stand.json` directly: keep the existing fields. The widget script itself is pasted into Scriptable by the owner.
- Tests: `python3 -m unittest discover -s tests -t .` (compares with UEFA's own table). Code check: `ruff check .`; GitHub runs both.
- After a merge nothing has to be started. The running job takes new Python code and data from `main` in its next round; a changed `update.yml` is used from the next run, at most about 6 hours later. Sooner: the owner clicks Actions → Update stand.json → Run workflow (Claude's key may not start workflows). Check: `gh run list -R micmaas2/uefa-coef -L 3`; runs that end as `cancelled` are normal, a newer run replaced them.
