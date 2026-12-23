# The Morning Box Score

A one-reader daily NBA paper for an iPad mini 2 (iOS 12). It's built for Safari 12, so it avoids newer JavaScript and CSS.

- `index.html`: the app. It loads `data/facts.json` and `data/stories.json`, checks for a new issue when the iPad wakes and every 15 minutes, and keeps the last issue in case the Wi-Fi drops.
- `scripts/fetch_facts.py` plus `.github/workflows/fetch.yml`: around 4:40 a.m. PT, pulls last night's scores, box scores, standings, schedule and headlines into `data/facts.json`.
- `ROUTINE.md`: instructions for the 6 a.m. scheduled Claude task that writes `data/stories.json` (three articles, number of the day, stat lab).
- `scripts/check_stories.py`: validates `stories.json` before it's pushed.

## iPad setup
1. In Safari, open the site and tap Share → Add to Home Screen. Open it from the home screen icon.
2. Settings → Accessibility → Guided Access: turn it on and set a passcode only you know.
3. Open the app, triple-click the Home button, and tap Start. To leave, triple-click and enter the passcode.
