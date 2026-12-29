# Oblique Docs Website

Static Cloudflare Workers front end for **Oblique Docs**.

**Live URL:** https://obliquedocs.sedegahkimathi.workers.dev

## Layout

- `source/landing-source.html` — the original exported landing page (unchanged)
- `tools/build_landing.py` — rebuilds `public/index.html` from the source, updating the download links, pointing the existing footer "Privacy policy" link at `/privacy/`, and adding the hidden-scrollbar CSS
- `public/index.html` — generated landing page
- `public/privacy/index.html` — privacy policy
- `public/assets/` — logo and fonts used by the privacy page
- `wrangler.toml` — Cloudflare Worker (static assets only, worker name `obliquedocs`)

## Build and deploy

```powershell
python tools/build_landing.py
wrangler deploy
```

When publishing a new app version, update `VERSION` in `tools/build_landing.py`, rebuild, and update the footer "Download" link in `public/privacy/index.html` to the new GitHub release asset URL.
