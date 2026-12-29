# uefa-coef

UEFA country coefficient tracker: GitHub Actions fetches results and writes `stand.json`; a Scriptable widget on the phone reads it. Explanation: `README.md`.

- **Public repo**: no personal data, tokens or private links. The ntfy topic is the GitHub secret `NTFY_TOPIC`. Commit with the noreply address.
- There is only `main`, because the bot commits results to it all day. Changes go through a feature branch and a pull request into `main`; never commit to `main` by hand.
- Files written by the bot: `stand.json`, `data/matches.json`, `data/unmapped.json`, `data/standings.json`. Leave them out of pull requests.
- The phone reads `stand.json` directly: keep the existing fields. The widget script itself is pasted into Scriptable by the owner.
- Tests: `python3 -m unittest discover -s tests -t .` (compares with UEFA's own table).
- After a merge that changes the workflow: `gh workflow run update.yml --ref main -f mode=watch`.
