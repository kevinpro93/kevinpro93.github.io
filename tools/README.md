# Site tools

Everything that depends on a game's status lives in `data/games.json`, and `tools/build.py` writes it into the site.
It uses only Python 3's standard library, so there is nothing to install.

## When Apple approves a game (e.g. Pharmacy Rush)

1. Wait until the game actually shows up on the App Store, then copy its ID: the number after `id` in its App Store URL.
2. Run:

   ```bash
   python3 tools/build.py release pharmacy-rush --app-id 1234567890
   ```

   This looks the ID up on the App Store first. If the ID isn't live yet, or belongs to a different app, it stops and
   changes nothing. Otherwise it copies the real release date, price, size and age rating into `data/games.json`
   and rebuilds the site. That switches on, everywhere at once:
   - the App Store badges and "Get it" buttons, with App Analytics campaign tokens (`ct=web-hero`, `web-header`, …)
   - the Smart App Banner on the game's page, support page and privacy page
   - the status pills, the home page card and the footers
   - the release date and download link in the structured data, `llms.txt` and `llms-full.txt`
3. Check the diff (`git diff`), commit and push.

## After editing anything else

Run `python3 tools/build.py` after editing `data/games.json` or any page. It only rewrites the parts between
`<!-- build:… -->` and `<!-- /build -->`; everything else is hand-written. `python3 tools/build.py check` also
confirms every released game's App Store ID is still live.

## Showing a version before it is released

Set `"mediaVersion"` in `data/games.json` to the version the pictures and video show. While it is higher than the game's
`"version"`, the site says so ("coming in the next update"), and every `"copy"` entry shows its `"before"` text. When the
release command brings `"version"` level, the notes disappear and the `"after"` texts take over. Nothing else to edit.

## Adding a future game

1. Add an entry to `data/games.json` with `"status": "coming-soon"` (copy the Pharmacy Rush entry as a template).
   Its home page poster uses `"wordmark"` (one entry per line), `"tagline"`, `"pitch"`, `"cardImage"` and `"cardImageWide"` (the larger picture's width).
2. Put its images in `assets/<slug>/` (screenshots as `NAME-420`/`NAME-840` in `.avif` and `.jpg`, plus `icon-160`, `icon-512.png`, `icon-64.png`).
3. Create `<slug>/index.html` (copy `pharmacy-rush/index.html`), `<slug>/support.html`, `<slug>/privacy.html` and `<slug>/facts.md`.
4. Add a `.theme-<slug>` colour block to `style.css`.
5. Run `python3 tools/build.py`. The home page, footers, sitemap and llms files pick it up automatically.

## URLs that must never move

`/app-ads.txt` (AdMob), `/support.html` and `/privacy.html` (Dung Ball Island's App Store support and privacy URLs),
`/pharmacy-rush/support.html` and `/pharmacy-rush/privacy.html`.
