from __future__ import annotations

import base64
import gzip
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "source" / "landing-source.html"
OUTPUT = ROOT / "public" / "index.html"

VERSION = "0.1.1"
RELEASE_BASE = f"https://github.com/sedegah/Oblique-Docs/releases/download/v{VERSION}"
DOWNLOAD_URL = f"{RELEASE_BASE}/ObliqueDocs-Setup-{VERSION}.exe"
MSIX_URL = f"{RELEASE_BASE}/ObliqueDocs-{VERSION}.msix"
DEB_URL = f"{RELEASE_BASE}/ObliqueDocs-{VERSION}-amd64.deb"
APPIMAGE_URL = f"{RELEASE_BASE}/ObliqueDocs-{VERSION}-x86_64.AppImage"
SITE_URL = "https://docs.obliquesuite.com"
PRIVACY_URL = "/privacy/"
GITHUB_URL = "https://github.com/sedegah/Oblique-Docs"
PAGE_TITLE = "Oblique Docs - Free Offline PDF &amp; Office Tools for Windows &amp; Linux"
META_DESCRIPTION = (
    "Oblique Docs is a fast, free, offline desktop app for Windows and Linux to "
    "merge, split, compress, convert, edit, OCR, and sign PDFs without your files "
    "leaving your computer."
)
STRUCTURED_DATA = json.dumps(
    {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "name": "Oblique Docs",
                "alternateName": ["ObliqueDocs", "oblique docs"],
                "url": f"{SITE_URL}/",
                "description": META_DESCRIPTION,
            },
            {
                "@type": "Organization",
                "name": "Oblique Docs",
                "url": f"{SITE_URL}/",
                "logo": f"{SITE_URL}/icon-512.png",
                "sameAs": [GITHUB_URL],
            },
            {
                "@type": "SoftwareApplication",
                "name": "Oblique Docs",
                "operatingSystem": "Windows 10, Windows 11, Linux",
                "applicationCategory": "UtilitiesApplication",
                "softwareVersion": VERSION,
                "url": f"{SITE_URL}/",
                "downloadUrl": DOWNLOAD_URL,
                "image": f"{SITE_URL}/og-image.png",
                "screenshot": f"{SITE_URL}/assets/app-preview.png",
                "description": META_DESCRIPTION,
                "offers": {
                    "@type": "Offer",
                    "price": "0",
                    "priceCurrency": "USD",
                },
                "author": {
                    "@type": "Person",
                    "name": "Kimathi Sedegah",
                    "url": GITHUB_URL,
                },
                "sameAs": [GITHUB_URL],
            },
        ],
    },
    ensure_ascii=False,
    separators=(",", ":"),
)
SCROLLBAR_CSS = (
    '<meta name="viewport" content="width=device-width, initial-scale=1">'
    f'<meta name="description" content="{META_DESCRIPTION}">'
    '<meta name="application-name" content="Oblique Docs">'
    '<meta name="keywords" content="Oblique Docs, ObliqueDocs, offline PDF tools, PDF editor, merge PDF, split PDF, compress PDF, convert PDF, sign PDF, OCR PDF, Windows PDF app, Linux PDF app">'
    '<meta name="author" content="Kimathi Sedegah">'
    '<meta name="robots" content="index, follow">'
    f'<link rel="canonical" href="{SITE_URL}/">'
    '<link rel="icon" type="image/svg+xml" href="/favicon.svg?v=2">'
    '<link rel="icon" type="image/png" sizes="512x512" href="/icon-512.png?v=2">'
    '<link rel="icon" type="image/png" sizes="192x192" href="/icon-192.png?v=2">'
    '<link rel="icon" type="image/png" sizes="48x48" href="/favicon-48x48.png?v=2">'
    '<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32x32.png?v=2">'
    '<link rel="icon" type="image/png" sizes="16x16" href="/favicon-16x16.png?v=2">'
    '<link rel="icon" href="/favicon.ico?v=2" sizes="any">'
    '<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png?v=2">'
    '<link rel="manifest" href="/site.webmanifest">'
    '<meta name="theme-color" content="#14111f">'
    '<meta property="og:type" content="website">'
    '<meta property="og:site_name" content="Oblique Docs">'
    f'<meta property="og:url" content="{SITE_URL}/">'
    f'<meta property="og:title" content="{PAGE_TITLE}">'
    f'<meta property="og:description" content="{META_DESCRIPTION}">'
    f'<meta property="og:image" content="{SITE_URL}/og-image.png">'
    '<meta name="twitter:card" content="summary_large_image">'
    f'<meta name="twitter:title" content="{PAGE_TITLE}">'
    f'<meta name="twitter:description" content="{META_DESCRIPTION}">'
    f'<meta name="twitter:image" content="{SITE_URL}/og-image.png">'
    f'<script type="application/ld+json">{STRUCTURED_DATA}</script>'
    "<style>html,body{background:#14111f;scrollbar-width:none;-ms-overflow-style:none}"
    "html::-webkit-scrollbar,body::-webkit-scrollbar{display:none}</style>"
)

MOBILE_CSS = """
.mob { display: none }
@media (max-width: 768px) { .desk { display: none } .mob { display: block } }
@keyframes in { from { translate: -40px 0; opacity: 0 } }
.mob ul li { animation: in .6s cubic-bezier(.2,.8,.2,1) both }
.mob ul li:nth-child(1) { animation-delay: 0.12s }
.mob ul li:nth-child(2) { animation-delay: 0.24s }
.mob ul li:nth-child(3) { animation-delay: 0.36s }
.mob ul li:nth-child(4) { animation-delay: 0.48s }
.mob ul li:nth-child(5) { animation-delay: 0.60s }
.mob ol li:nth-child(1) { animation: in .6s 0.75s both, on 9s 1.8s infinite }
.mob ol li:nth-child(2) { animation: in .6s 0.90s both, on 9s 4.8s infinite }
.mob ol li:nth-child(3) { animation: in .6s 1.05s both, on 9s 7.8s infinite }
@keyframes lift { 50% { translate: 0 -8px } }
.mob ol + *, .mob section:last-of-type { animation: lift 4s 2s ease-in-out infinite }
@media (prefers-reduced-motion: reduce) { .mob ul li, .mob ol li, .mob section { animation: none !important } }
@keyframes reveal { from { translate: 0 48px; opacity: 0 } to { translate: 0 0; opacity: 1 } }
@keyframes revealZoom { from { translate: 0 56px; scale: .96; opacity: 0 } to { translate: 0 0; scale: 1; opacity: 1 } }
@keyframes revealLeft { from { translate: -40px 0; opacity: 0 } to { translate: 0 0; opacity: 1 } }
@keyframes revealRight { from { translate: 40px 0; opacity: 0 } to { translate: 0 0; opacity: 1 } }
@keyframes grow { from { scale: 0 1 } to { scale: 1 1 } }
@media (prefers-reduced-motion: no-preference) {
  html { scroll-behavior: smooth }
  @supports (animation-timeline: view()) {
    body::before {
      content: "";
      position: fixed;
      top: 0; left: 0; right: 0;
      height: 4px;
      z-index: 99;
      background: linear-gradient(90deg, #9d95f0 0%, #e9815f 100%);
      transform-origin: 0 0;
      animation: grow linear both;
      animation-timeline: scroll(root);
    }
    .desk > section:nth-of-type(2) img {
      animation: revealZoom linear both !important;
      animation-timeline: view() !important;
      animation-range: entry 0% cover 38% !important;
    }
    .desk h2, .desk #download a.big {
      animation: reveal linear both !important;
      animation-timeline: view() !important;
      animation-range: entry 0% cover 32% !important;
    }
    .desk ol {
      animation: revealLeft linear both !important;
      animation-timeline: view() !important;
      animation-range: entry 0% cover 36% !important;
    }
    .desk .demo {
      animation: revealRight linear both !important;
      animation-timeline: view() !important;
      animation-range: entry 0% cover 36% !important;
    }
    .desk #tools > div > div {
      animation: reveal linear both !important;
      animation-timeline: view() !important;
      animation-range: entry 0% cover 34% !important;
    }
    .desk #tools > div > div:nth-child(2) { animation-range: entry 4% cover 38% !important; }
    .desk #tools > div > div:nth-child(3) { animation-range: entry 8% cover 42% !important; }
    .desk #tools > div > div:nth-child(4) { animation-range: entry 12% cover 46% !important; }
    .desk #tools > div > div:nth-child(5) { animation-range: entry 16% cover 50% !important; }
    .mob ul li, .mob ol, .mob section:last-of-type {
      animation: reveal linear both !important;
      animation-timeline: view() !important;
      animation-range: entry 0% entry 100% !important;
    }
  }
}
.mcta { display: flex; align-items: center; gap: 16px; padding: 14px 22px; margin-right: 8px; background: #14111f; color: #eeebf7; text-decoration: none; box-shadow: 8px 8px 0 #e9815f; transition: translate .15s, box-shadow .15s }
a.mcta:hover, a.mcta:active { color: #eeebf7; translate: 4px 4px; box-shadow: 4px 4px 0 #e9815f }
.mob .tag { animation: bob 4s ease-in-out infinite }
.nav-tools-btn { display: inline-flex; align-items: center; gap: 12px; padding: 10px 22px; background: #302b3f; color: #eeebf7; font-weight: 700; font-size: 15px; text-decoration: none; letter-spacing: -.01em; clip-path: polygon(10px 0, 100% 0, calc(100% - 10px) 100%, 0 100%); transition: background .15s, color .15s, transform .15s; }
.nav-tools-btn:hover { background: #3d3752; color: #ffffff; transform: translateY(-1px); }
.nav-tools-bars { display: inline-flex; align-items: center; gap: 2.5px; }
.nav-tools-bars i { display: block; width: 4px; height: 15px; transform: skewX(-14deg); }
.nav-tools-arrow { display: inline-block; font-size: 15px; line-height: 1; transition: transform .15s; }
.nav-tools-btn:hover .nav-tools-arrow { transform: translateX(3px); }
:root { --hdr-h: clamp(58px, 7.2vh, 84px); --site-w: clamp(1140px, 76vw, 1440px); }
.desk > header > div, .desk > section:not(.hero-sec):not(#download), .desk #download > a > div, .ob-footer-in { max-width: var(--site-w) !important; }
.desk > header > div { min-height: var(--hdr-h) !important; }
.hero-sec { background: #14111f; overflow: hidden; text-align: center; height: calc(100svh - var(--hdr-h)); min-height: 520px; display: flex; flex-direction: column; }
.hero-in { width: 100%; max-width: var(--site-w); height: 100%; margin: 0 auto; padding: clamp(12px, 2.5vh, 48px) 24px 0; box-sizing: border-box; display: flex; flex-direction: column; justify-content: space-between; }
.hero-top { margin: auto 0; padding-bottom: clamp(14px, 2.4vh, 40px); }
.hero-h1 { margin: 0; font-family: 'Bricolage Grotesque', system-ui, sans-serif; font-weight: 800; letter-spacing: -.035em; font-size: clamp(56px, min(9.4vw, 15.2vh), 184px); line-height: 1.03; font-style: oblique 10deg; }
.hero-h1 span { display: inline-block; background: #9d95f0; color: #14111f; padding: 0 clamp(22px, 2.6vw, 44px) clamp(4px, .6vh, 10px) clamp(16px, 1.9vw, 30px); clip-path: polygon(24px 0, 100% 0, calc(100% - 24px) 100%, 0 100%); }
.hero-sub { font-size: clamp(17px, min(1.8vw, 2.6vh), 28px); color: #c4bfd6; margin: clamp(14px, 2.5vh, 34px) auto clamp(18px, 3vh, 40px); max-width: 30em; }
.hero-cta { display: flex; flex-wrap: wrap; gap: clamp(12px, 1.4vw, 20px); justify-content: center; }
.hero-stage { position: relative; flex-shrink: 0; height: clamp(210px, 40vh, 520px); display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: clamp(8px, 1vw, 14px); align-items: end; }
.hb { display: inline-flex; align-items: center; gap: 11px; min-height: clamp(48px, 6.6vh, 72px); padding: 0 clamp(22px, 2.3vw, 38px); border-radius: 10px; font-weight: 700; font-size: clamp(15px, min(1.45vw, 2.2vh), 21px); text-decoration: none; transition: translate .15s }
.hb:hover { translate: 0 -3px }
a.solid, a.solid:hover { background: #9d95f0; color: #14111f }
a.line { box-shadow: inset 0 0 0 2px #4a4361 }
.desk > section:nth-of-type(2) { padding-top: clamp(96px, 12vh, 160px) !important; }
.col { position: relative; z-index: 1; box-sizing: border-box; padding: clamp(14px, 2.4vh, 28px) 10px 28px; margin-bottom: -14px; border-radius: 14px 14px 0 0; color: #14111f; display: flex; flex-direction: column; gap: clamp(4px, .6vh, 8px); font-size: clamp(11.5px, min(1.1vw, 1.75vh), 17px); font-weight: 600; animation: rise .7s both; transition: translate .2s }
.col b { font-family: 'Bricolage Grotesque', system-ui, sans-serif; font-weight: 800; letter-spacing: -.035em; font-size: clamp(18px, min(2.3vw, 3.5vh), 36px); line-height: 1.05; }
.col-tall { height: calc(88% + 14px); }
.col-mid { height: calc(73% + 14px); }
.col-low { height: calc(55% + 14px); }
.col:hover { translate: 0 -8px }
.sheet { position: absolute; left: 50%; margin-left: calc(clamp(96px, 14vh, 200px) / -2); bottom: 42%; width: clamp(96px, 14vh, 200px); height: clamp(124px, 18.2vh, 260px); box-sizing: border-box; padding: clamp(12px, 1.9vh, 26px) clamp(10px, 1.5vh, 22px); background: #f1effa; display: flex; flex-direction: column; gap: clamp(7px, 1.2vh, 16px); rotate: 6deg; animation: drop 4s ease-in-out infinite }
.sheet img { width: clamp(28px, 4.2vh, 52px); height: clamp(28px, 4.2vh, 52px); }
@keyframes drop { 0% { translate: 0 -22%; opacity: 0 } 25%, 70% { translate: 0 0; opacity: 1 } 100% { translate: 0 65%; opacity: 1 } }
@keyframes wipe { from { clip-path: polygon(26px 0, 26px 0, 0 100%, 0 100%) } }
@keyframes spin { from { rotate: -270deg; scale: .4 } }
@keyframes press { 0%, 14%, 100% { translate: 0 0 } 7% { translate: 0 5px } }
@keyframes nudge { 50% { translate: 14px 0 } }
@keyframes pulse { 0%, 100% { box-shadow: 8px 8px 0 #e9815f } 50% { box-shadow: 4px 4px 0 #e8c252 } }
@media (prefers-reduced-motion: no-preference) {
  .desk h1 span { animation: wipe .7s .45s cubic-bezier(.2,.8,.2,1) backwards }
  .desk section p { animation: rise .7s .25s backwards }
  .desk .hb { animation: rise .6s .45s backwards }
  .desk .hb + .hb { animation-delay: .6s }
  .desk header img { animation: spin 1s cubic-bezier(.2,.8,.2,1) backwards }
  .desk kbd { display: inline-block; animation: press 3s infinite }
  .desk div:nth-child(2) > kbd { animation-delay: 1s }
  .desk div:nth-child(3) > kbd { animation-delay: 2s }
  .desk a.big svg { animation: nudge 1.4s ease-in-out infinite }
  .mob header img { animation: spin 1s cubic-bezier(.2,.8,.2,1) backwards }
  .mob h1 { animation: rise .7s both }
  .mob h1 + p { animation: rise .7s .25s backwards }
  .mob .mcta { animation: pulse 2.4s 1s ease-in-out infinite }
}
@media (prefers-reduced-motion: reduce) { .col, .sheet, .hb, .desk h1 span, .desk section p, .desk header img, .desk kbd, .desk a.big svg, .mob header img, .mob h1, .mob h1 + p, .mob .mcta { animation: none; transition: none } }
.dl-veil { position: fixed; inset: 0; z-index: 9999; background: rgba(10,8,18,.78); backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px); display: none; align-items: center; justify-content: center; padding: 20px; box-sizing: border-box; }
.dl-veil:target, .dl-veil.open { display: flex; animation: dlFade .18s ease-out both; }
.dl-backdrop { position: fixed; inset: 0; z-index: 0; cursor: default; }
@keyframes dlFade { from { opacity: 0 } to { opacity: 1 } }
.dl-modal { position: relative; z-index: 1; width: 100%; max-width: 920px; background: #13111c; border: 1px solid #2f2a45; border-radius: 24px; padding: 36px 36px 30px; box-sizing: border-box; box-shadow: 0 28px 80px rgba(0,0,0,.6); color: #eeebf7; font-family: 'Instrument Sans', system-ui, sans-serif; max-height: 92vh; overflow-y: auto; scrollbar-width: none; -ms-overflow-style: none; }
.dl-modal::-webkit-scrollbar { display: none; }
.dl-close { position: absolute; top: 24px; right: 24px; width: 38px; height: 38px; border-radius: 999px; border: 1px solid #352f4d; background: #1d192b; color: #c4bfd6; font-size: 18px; line-height: 1; cursor: pointer; display: flex; align-items: center; justify-content: center; text-decoration: none; transition: background .15s, color .15s, border-color .15s; }
.dl-close:hover { background: #2c2642; color: #ffffff; border-color: #9d95f0; }
.ob-footer { background: #100e1a; border-top: 1px solid #262138; color: #c4bfd6; font-family: 'Instrument Sans', system-ui, sans-serif; }
.ob-footer-in { max-width: 1140px; margin: 0 auto; padding: 64px 28px 36px; box-sizing: border-box; }
.ob-footer-top { display: grid; grid-template-columns: minmax(0, 1.5fr) repeat(2, minmax(150px, 0.7fr)); gap: 48px; align-items: start; }
.ob-footer-brand { display: inline-flex; align-items: center; gap: 12px; font-family: 'Bricolage Grotesque', system-ui, sans-serif; font-weight: 800; font-size: 26px; letter-spacing: -.03em; color: #ffffff; text-decoration: none; }
.ob-footer-brand img { width: 38px; height: 38px; border-radius: 10px; }
.ob-footer-desc { margin: 14px 0 0; font-size: 15px; line-height: 1.55; color: #a9a2c4; max-width: 34ch; }
.ob-footer-col h4 { margin: 0 0 14px; font-size: 11.5px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; color: #8b84a8; }
.ob-footer-col a { display: block; padding: 6px 0; font-size: 14.5px; font-weight: 600; color: #dcd8ee; text-decoration: none; transition: color .15s, transform .15s; }
.ob-footer-col a:hover { color: #9d95f0; transform: translateX(3px); }
.ob-footer-bot { display: flex; flex-wrap: wrap; gap: 16px; justify-content: space-between; align-items: center; margin-top: 48px; padding-top: 24px; border-top: 1px solid #221d33; font-size: 13.5px; color: #8f88ab; }
.ob-footer-bot a { color: #d5d0eb; text-decoration: none; border-bottom: 1px solid #494169; padding-bottom: 1px; transition: color .15s, border-color .15s; }
.ob-footer-bot a:hover { color: #ffffff; border-color: #9d95f0; }
@media (max-width: 780px) { .ob-footer-top { grid-template-columns: 1fr; gap: 32px; } }
.dl-kick { font-size: 12px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; color: #9d95f0; margin-bottom: 10px; }
.dl-title { margin: 0 0 10px; font-family: 'Bricolage Grotesque', system-ui, sans-serif; font-weight: 800; font-size: clamp(28px, 4vw, 42px); letter-spacing: -.03em; line-height: 1.05; color: #ffffff; padding-right: 44px; }
.dl-sub { margin: 0 0 28px; font-size: 15px; color: #b8b2cf; max-width: 48em; }
.dl-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
@media (max-width: 780px) { .dl-grid { grid-template-columns: 1fr; } .dl-modal { padding: 26px 20px 22px; } }
.dl-card { display: flex; flex-direction: column; background: #ffffff; color: #14111f; border-radius: 18px; padding: 22px 22px 18px; text-decoration: none; transition: transform .16s ease, box-shadow .16s ease; }
.dl-card:hover { color: #14111f; transform: translateY(-4px); box-shadow: 0 14px 32px rgba(0,0,0,.35); }
.dl-icon { width: 42px; height: 42px; border-radius: 11px; background: #14111f; color: #ffffff; display: flex; align-items: center; justify-content: center; margin-bottom: 18px; }
.dl-eyebrow { font-size: 11px; font-weight: 700; letter-spacing: .1em; text-transform: uppercase; color: #6b6485; margin-bottom: 6px; }
.dl-card h3 { margin: 0 0 10px; font-family: 'Bricolage Grotesque', system-ui, sans-serif; font-weight: 800; font-size: 24px; letter-spacing: -.025em; color: #14111f; }
.dl-card p { margin: 0 0 22px; font-size: 13.5px; line-height: 1.5; color: #4b4563; flex: 1; }
.dl-foot { display: flex; align-items: center; justify-content: space-between; padding-top: 14px; border-top: 1px solid #e6e3f0; font-weight: 700; font-size: 14px; color: #14111f; }
.dl-note { margin-top: 20px; font-size: 13px; color: #9c95b8; }
@media (max-height: 820px) {
  .dl-modal { padding: 22px 26px 20px; }
  .dl-kick { margin-bottom: 6px; }
  .dl-title { font-size: clamp(24px, 3.2vw, 34px); margin-bottom: 6px; }
  .dl-sub { margin-bottom: 16px; font-size: 14px; }
  .dl-grid { gap: 12px; }
  .dl-card { padding: 15px 18px 13px; border-radius: 15px; }
  .dl-icon { width: 34px; height: 34px; margin-bottom: 10px; border-radius: 9px; }
  .dl-card h3 { font-size: 20px; margin-bottom: 6px; }
  .dl-card p { margin-bottom: 12px; font-size: 13px; line-height: 1.42; }
  .dl-foot { padding-top: 10px; font-size: 13.5px; }
  .dl-note { margin-top: 14px; font-size: 12.5px; }
}
@media (prefers-reduced-motion: reduce) { .mob .tag, .mcta, .nav-tools-btn, .dl-card { animation: none; transition: none } }
"""

MOBILE_HTML = f"""<div class="mob">
<header style="display:flex;align-items:center;gap:10px;padding:18px 20px;background:#14111f;font-family:'Bricolage Grotesque',system-ui,sans-serif;font-weight:800;letter-spacing:-.035em;font-size:22px"><img src="bdf84edd-c019-452e-a903-2319dc27929e" alt="" style="width:32px;height:32px"><span>oblique <span style="color:#9d95f0">docs</span></span></header>
<section style="background:#9d95f0;color:#14111f;padding:36px 20px 40px;overflow:clip"><h1 style="margin:0;font-family:'Bricolage Grotesque',system-ui,sans-serif;font-weight:800;letter-spacing:-.035em;font-size:clamp(64px,22vw,92px);line-height:.92;font-style:oblique 10deg">Drop it.<br>Fix it.</h1>
<p style="font-size:19px;font-weight:600;margin:18px 0 24px;max-width:17em">Merge, sign and shrink PDFs without your files leaving your computer.</p>
<div aria-hidden="true" style="position:relative;height:230px;margin-bottom:28px;background:repeating-linear-gradient(115deg,#24202f 0 18px,#3a3452 18px 34px)"><div style="position:absolute;left:50%;margin-left:-70px;top:24px;width:140px;height:182px;box-sizing:border-box;padding:20px 16px;background:#f1effa;transform:rotate(7deg);display:flex;flex-direction:column;gap:12px;box-shadow:9px 9px 0 #14111f"><img src="bdf84edd-c019-452e-a903-2319dc27929e" alt="" style="width:40px;height:40px"><span style="height:8px;width:100%;background:#cfcbe0"></span><span style="height:8px;width:80%;background:#cfcbe0"></span><span style="height:8px;width:92%;background:#cfcbe0"></span><span style="height:8px;width:60%;background:#cfcbe0"></span></div><span class="tag" style="position:absolute;left:18px;top:28px;font-family:'Bricolage Grotesque',system-ui,sans-serif;font-weight:800;letter-spacing:-.035em;font-size:19px;background:#e9815f;color:#14111f;padding:8px 22px;clip-path:polygon(12px 0,100% 0,calc(100% - 12px) 100%,0 100%);animation-delay:0s">Merge</span><span class="tag" style="position:absolute;right:22px;top:66px;font-family:'Bricolage Grotesque',system-ui,sans-serif;font-weight:800;letter-spacing:-.035em;font-size:19px;background:#62b7dc;color:#14111f;padding:8px 22px;clip-path:polygon(12px 0,100% 0,calc(100% - 12px) 100%,0 100%);animation-delay:-1.3s">Sign</span><span class="tag" style="position:absolute;left:30px;bottom:24px;font-family:'Bricolage Grotesque',system-ui,sans-serif;font-weight:800;letter-spacing:-.035em;font-size:19px;background:#a9cf63;color:#14111f;padding:8px 22px;clip-path:polygon(12px 0,100% 0,calc(100% - 12px) 100%,0 100%);animation-delay:-2.6s">Compress</span></div>
<a class="mcta" href="#choose-download" data-dl-open="1"><svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v11"></path><path d="M7.5 9.5L12 14l4.5-4.5"></path><path d="M4 19h16"></path></svg><span style="flex:1"><b style="font-family:'Bricolage Grotesque',system-ui,sans-serif;font-weight:800;letter-spacing:-.035em;font-size:23px;display:block">Download the app</b><small style="font-size:13px;color:#c4bfd6">Oblique Docs for Windows &amp; Linux</small></span></a></section>
<section style="padding:32px 16px"><h2 style="margin:0 0 20px;font-family:'Bricolage Grotesque',system-ui,sans-serif;font-weight:800;letter-spacing:-.035em;font-size:28px;line-height:1">What it does</h2><ul style="list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px"><li style="background:#e9815f;color:#14111f;padding:8px 22px;font-size:14px;clip-path:polygon(14px 0,100% 0,calc(100% - 14px) 100%,0 100%)"><b style="font-family:'Bricolage Grotesque',system-ui,sans-serif;font-weight:800;letter-spacing:-.035em;font-size:18px;display:block">Organize</b>Merge, split and reorder pages</li><li style="background:#a9cf63;color:#14111f;padding:8px 22px;font-size:14px;clip-path:polygon(14px 0,100% 0,calc(100% - 14px) 100%,0 100%)"><b style="font-family:'Bricolage Grotesque',system-ui,sans-serif;font-weight:800;letter-spacing:-.035em;font-size:18px;display:block">Optimize</b>Compress, repair and OCR</li><li style="background:#e8c252;color:#14111f;padding:8px 22px;font-size:14px;clip-path:polygon(14px 0,100% 0,calc(100% - 14px) 100%,0 100%)"><b style="font-family:'Bricolage Grotesque',system-ui,sans-serif;font-weight:800;letter-spacing:-.035em;font-size:18px;display:block">Convert</b>To and from PDF</li><li style="background:#62b7dc;color:#14111f;padding:8px 22px;font-size:14px;clip-path:polygon(14px 0,100% 0,calc(100% - 14px) 100%,0 100%)"><b style="font-family:'Bricolage Grotesque',system-ui,sans-serif;font-weight:800;letter-spacing:-.035em;font-size:18px;display:block">Edit</b>Rotate, crop and watermark</li><li style="background:#dd85bc;color:#14111f;padding:8px 22px;font-size:14px;clip-path:polygon(14px 0,100% 0,calc(100% - 14px) 100%,0 100%)"><b style="font-family:'Bricolage Grotesque',system-ui,sans-serif;font-weight:800;letter-spacing:-.035em;font-size:18px;display:block">Security</b>Sign, protect and unlock</li></ul></section>
<section style="padding:0 16px 32px"><h2 style="margin:0 0 16px;font-family:'Bricolage Grotesque',system-ui,sans-serif;font-weight:800;letter-spacing:-.035em;font-size:28px;line-height:1">How it works</h2><ol style="list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px"><li style="background:#302b3f;box-shadow:inset 4px 0 #e9815f;padding:10px 16px"><b>1. Add your files</b><div style="font-size:14px;color:#c4bfd6">Choose the PDFs you want to work on.</div></li><li style="background:#302b3f;box-shadow:inset 4px 0 #e9815f;padding:10px 16px"><b>2. Pick a tool</b><div style="font-size:14px;color:#c4bfd6">Merge, compress, sign and more.</div></li><li style="background:#302b3f;box-shadow:inset 4px 0 #e9815f;padding:10px 16px"><b>3. Save a new copy</b><div style="font-size:14px;color:#c4bfd6">PDF files are saved as new copies.</div></li></ol></section>
<section style="margin:0 16px 40px;padding:22px;background:#9d95f0;color:#14111f"><h2 style="margin:0 0 16px;font-family:'Bricolage Grotesque',system-ui,sans-serif;font-weight:800;letter-spacing:-.035em;font-size:28px;line-height:1">Your files stay here</h2><p style="margin:0">Work on contracts, transcripts and ID scans on your own computer.</p></section>
<footer id="mdownload" style="background:#14111f;padding:28px 20px;color:#c4bfd6"><a href="{PRIVACY_URL}" style="display:inline-block;padding:12px 0;font-weight:600">Privacy policy</a><div style="margin-top:12px">© 2026 Oblique Docs<br>Developed by <a href="{GITHUB_URL}" target="_blank" rel="noopener noreferrer" style="color:inherit;text-decoration:underline;text-underline-offset:3px">Kimathi Sedegah</a></div></footer>
</div>
<div id="choose-download" class="dl-veil" role="dialog" aria-modal="true" aria-labelledby="dl-heading">
  <a href="#_close" class="dl-backdrop" aria-label="Close download options"></a>
  <div class="dl-modal">
    <a href="#_close" class="dl-close" id="dl-close" aria-label="Close">✕</a>
    <div class="dl-kick">Choose your installer</div>
    <h2 class="dl-title" id="dl-heading">Download Oblique Docs</h2>
    <p class="dl-sub">All options install the same Oblique Docs app. Choose the installer that works best for your system.</p>
    <div class="dl-grid">
      <a class="dl-card" href="{DOWNLOAD_URL}">
        <div class="dl-icon" aria-hidden="true"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/></svg></div>
        <div class="dl-eyebrow">Classic setup</div>
        <h3>EXE installer</h3>
        <p>A guided Windows setup that works on Windows 10 and Windows 11. Choose this if you are not sure which one to pick.</p>
        <div class="dl-foot"><span>Download .exe</span><span>↓</span></div>
      </a>
      <a class="dl-card" href="{MSIX_URL}">
        <div class="dl-icon" aria-hidden="true"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg></div>
        <div class="dl-eyebrow">App package</div>
        <h3>MSIX package</h3>
        <p>The modern MSIX app package for Windows 10 and Windows 11 with clean install and uninstall support.</p>
        <div class="dl-foot"><span>Download .msix</span><span>↓</span></div>
      </a>
      <a class="dl-card" href="{DEB_URL}">
        <div class="dl-icon" aria-hidden="true"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="4 17 10 11 4 5"/><line x1="12" y1="19" x2="20" y2="19"/></svg></div>
        <div class="dl-eyebrow">Debian / Ubuntu</div>
        <h3>DEB package</h3>
        <p>Native Debian and Ubuntu package for 64-bit Linux desktops with Applications menu and PDF file integration.</p>
        <div class="dl-foot"><span>Download .deb</span><span>↓</span></div>
      </a>
      <a class="dl-card" href="{APPIMAGE_URL}">
        <div class="dl-icon" aria-hidden="true"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3"/><path d="M9 12l2 2 4-4"/></svg></div>
        <div class="dl-eyebrow">Universal Linux</div>
        <h3>AppImage</h3>
        <p>Portable single-file Linux app for Fedora, Arch, openSUSE, and other 64-bit Linux desktops. No install needed.</p>
        <div class="dl-foot"><span>Download .AppImage</span><span>↓</span></div>
      </a>
    </div>
    <div class="dl-note">Not sure? Choose the EXE installer on Windows, DEB on Ubuntu/Debian, or AppImage on Fedora/Arch/openSUSE.</div>
  </div>
</div>"""

DESKTOP_HERO_HTML = f"""<section class="hero-sec"><div class="hero-in">
<div class="hero-top">
<h1 class="hero-h1">Drop it. <span>Fix it.</span></h1>
<p class="hero-sub">Merge, sign, shrink or convert your PDFs without your files leaving your computer.</p>
<div class="hero-cta"><a class="hb solid" href="#choose-download" data-dl-open="1"><svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M12 3v12m-6-5 6 6 6-6M4 21h16"></path></svg>Download for Windows</a><a class="hb line" href="{DEB_URL}"><svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M12 3v12m-6-5 6 6 6-6M4 21h16"></path></svg>Download for Linux</a></div>
</div>
<div class="hero-stage">
<span class="sheet" aria-hidden="true"><img src="bdf84edd-c019-452e-a903-2319dc27929e" alt=""><span style="height:8px;width:100%;background:#cfcbe0"></span><span style="height:8px;width:82%;background:#cfcbe0"></span><span style="height:8px;width:94%;background:#cfcbe0"></span><span style="height:8px;width:64%;background:#cfcbe0"></span></span><div class="col col-tall" style="background:#e9815f;animation-delay:0.0s"><b>Organize</b><span>Merge · Split · Reorder</span></div><div class="col col-mid" style="background:#a9cf63;animation-delay:0.08s"><b>Optimize</b><span>Compress · Repair · OCR</span></div><div class="col col-low" style="background:#e8c252;animation-delay:0.16s"><b>Convert</b><span>To and from PDF</span></div><div class="col col-mid" style="background:#62b7dc;animation-delay:0.24s"><b>Edit</b><span>Rotate · Crop · Watermark</span></div><div class="col col-tall" style="background:#dd85bc;animation-delay:0.32s"><b>Security</b><span>Sign · Protect · Unlock</span></div></div></div></section>"""

DESKTOP_FOOTER_HTML = f"""<footer class="ob-footer">
  <div class="ob-footer-in">
    <div class="ob-footer-top">
      <div>
        <div class="ob-footer-brand"><img src="bdf84edd-c019-452e-a903-2319dc27929e" alt=""><span>oblique <span style="color:#9d95f0">docs</span></span></div>
        <p class="ob-footer-desc">Fast, private PDF and Office tools that keep every file on your computer.</p>
      </div>
      <nav class="ob-footer-col" aria-label="Product">
        <h4>Product</h4>
        <a href="#tools">All tools</a>
        <a href="#choose-download" data-dl-open="1">Download</a>
        <a href="{GITHUB_URL}/releases" target="_blank" rel="noopener noreferrer">Releases</a>
      </nav>
      <nav class="ob-footer-col" aria-label="Project">
        <h4>Project</h4>
        <a href="{PRIVACY_URL}">Privacy policy</a>
        <a href="{GITHUB_URL}" target="_blank" rel="noopener noreferrer">GitHub</a>
      </nav>
    </div>
    <div class="ob-footer-bot">
      <span>© 2026 Oblique Docs</span>
      <span>Developed by <a href="{GITHUB_URL}" target="_blank" rel="noopener noreferrer">Kimathi Sedegah</a></span>
    </div>
  </div>
</footer>"""

MODAL_ESCAPE_SCRIPT = """<script>(function(){function v(){return document.getElementById('choose-download');}function open(e){if(e)e.preventDefault();var el=v();if(el)el.classList.add('open');}function close(e){if(e)e.preventDefault();var el=v();if(el)el.classList.remove('open');if(location.hash==='#choose-download'){try{history.replaceState(null,'',location.pathname+location.search);}catch(_){location.hash='#_close';}}}document.addEventListener('click',function(e){var t=e.target&&e.target.closest?e.target.closest('a'):null;if(!t)return;var h=t.getAttribute('href');if(h==='#choose-download')return open(e);if(h==='#_close')return close(e);},true);document.addEventListener('keydown',function(e){if(e.key==='Escape')close();});})();</script>"""

LOGO_ID = "bdf84edd-c019-452e-a903-2319dc27929e"
PREVIEW_ID = "b319c5a9-cd59-4d38-ac0b-af37265038a4"
RUNTIME_SCRIPT_ID = "04c90e28-dc5f-4ea1-ae4f-258a8e5f7a66"
FONT_IDS = {
    "d189709c-d88d-44ef-a729-84adf0dbc8c7": "bricolage-grotesque-800.woff2",
    "c09fd9be-46d3-417e-b128-0c74101af027": "instrument-sans.woff2",
}


def decode_asset(entry: dict) -> bytes:
    raw = base64.b64decode(entry["data"])
    return gzip.decompress(raw) if entry.get("compressed") else raw


def main() -> None:
    html = SOURCE.read_text(encoding="utf-8")

    template_match = re.search(
        r'(<script type="__bundler/template">)(.*?)(</script>)', html, re.DOTALL
    )
    if not template_match:
        raise SystemExit("Could not find the bundled template")
    template = json.loads(template_match.group(2))

    # Wire all 3 desktop download triggers to open the installer picker modal.
    download_count = template.count('href="#download"')
    if download_count != 3:
        raise SystemExit(f"Expected 3 download links, found {download_count}")
    template = template.replace('href="#download"', 'href="#choose-download" data-dl-open="1"')

    privacy_count = template.count('href="#privacy"')
    if privacy_count != 1:
        raise SystemExit(f"Expected 1 privacy link, found {privacy_count}")
    template = template.replace('href="#privacy"', f'href="{PRIVACY_URL}"')

    # Hide scrollbars, inject SEO metadata, and add responsive mobile/desktop CSS.
    title = "<title>Oblique Docs</title>"
    if template.count(title) != 1:
        raise SystemExit("Could not find the page title")
    template = template.replace(
        title, f"<title>{PAGE_TITLE}</title>" + SCROLLBAR_CSS + f"<style>{MOBILE_CSS}</style>", 1
    )

    # Redesign the desktop header "All tools" link into the oblique 5-bar button.
    old_nav_btn = '<a href="#tools" style="padding:12px 0;font-weight:600">All tools</a>'
    new_nav_btn = (
        '<a href="#tools" class="nav-tools-btn">'
        '<span class="nav-tools-bars" aria-hidden="true">'
        '<i style="background:#e9815f"></i>'
        '<i style="background:#a9cf63"></i>'
        '<i style="background:#e8c252"></i>'
        '<i style="background:#62b7dc"></i>'
        '<i style="background:#dd85bc"></i>'
        '</span>'
        '<span>All tools</span>'
        '<span class="nav-tools-arrow" aria-hidden="true">&#8594;</span>'
        '</a>'
    )
    if old_nav_btn in template:
        template = template.replace(old_nav_btn, new_nav_btn, 1)

    # Replace Windows-only icon and copy so the site reflects Windows & Linux support.
    win_svg_path = '<path d="M2 4l9-1.3V11H2zM12 2.5L22 1v10H12zM2 12h9v8.3L2 19zM12 12h10v11l-10-1.5z"></path>'
    universal_dl_path = (
        '<path d="M12 3v11m0 0l-4.5-4.5M12 14l4.5-4.5M4 19h16" '
        'fill="none" stroke="currentColor" stroke-width="2.4" '
        'stroke-linecap="round" stroke-linejoin="round"></path>'
    )
    template = template.replace(win_svg_path, universal_dl_path)
    template = template.replace("Oblique Docs for Windows", "Oblique Docs for Windows &amp; Linux")

    # Replace desktop hero with the redesigned PC / large-tablet hero from Main-html.zip.
    hero_re = re.compile(r'<section style="background:#14111f;overflow:hidden">.*?</section>', re.DOTALL)
    if not hero_re.search(template):
        raise SystemExit("Could not locate desktop hero section")
    template = hero_re.sub(DESKTOP_HERO_HTML, template, count=1)

    # Replace desktop footer with redesigned structured footer.
    footer_re = re.compile(r'<footer style="background:#14111f">.*?</footer>', re.DOTALL)
    if not footer_re.search(template):
        raise SystemExit("Could not locate desktop footer")
    template = footer_re.sub(DESKTOP_FOOTER_HTML, template, count=1)

    # Wrap desktop UI in .desk and append .mob redesign (desktop stays untouched).
    desk_open = '<header style="background:#14111f">'
    desk_close = "</footer>\n</div></x-dc>"
    if desk_open not in template or desk_close not in template:
        raise SystemExit("Could not locate desktop container boundaries")
    template = template.replace(desk_open, '<div class="desk">' + desk_open, 1)
    template = template.replace(desk_close, "</footer></div>\n" + MOBILE_HTML + "\n</div></x-dc>", 1)
    template = template.replace("</body>", MODAL_ESCAPE_SCRIPT + "\n</body>", 1)

    # Move <helmet> styles into <head> and unwrap the static <x-dc> shell so the
    # page renders immediately with zero JS unpacking or loading screen.
    helmet_match = re.search(r"<helmet>(.*?)</helmet>", template, re.DOTALL)
    if not helmet_match:
        raise SystemExit("Could not find <helmet> block")
    helmet_css = helmet_match.group(1)
    template = template[: helmet_match.start()] + template[helmet_match.end() :]
    template = template.replace(f'<script src="{RUNTIME_SCRIPT_ID}"></script>', "", 1)
    template = template.replace("</head>", helmet_css + "\n</head>", 1)
    template = template.replace("<x-dc>", "", 1)
    template = template.replace("</x-dc>", "", 1)
    template = re.sub(
        r'<script type="text/x-dc"[^>]*>.*?</script>\s*', "", template, flags=re.DOTALL
    )

    # Replace bundled asset UUIDs with direct static paths under /assets/.
    asset_urls = {
        LOGO_ID: "/assets/logo.png",
        PREVIEW_ID: "/assets/app-preview.png",
        **{asset_id: f"/assets/fonts/{filename}" for asset_id, filename in FONT_IDS.items()},
    }
    for asset_id, url in asset_urls.items():
        template = template.replace(asset_id, url)

    # Copy assets used by the landing and privacy pages (and keep the font licence with them).
    manifest_match = re.search(
        r'<script type="__bundler/manifest">(.*?)</script>', html, re.DOTALL
    )
    if not manifest_match:
        raise SystemExit("Could not find the bundled manifest")
    manifest = json.loads(manifest_match.group(1))

    assets = ROOT / "public" / "assets"
    fonts = assets / "fonts"
    assets.mkdir(parents=True, exist_ok=True)
    fonts.mkdir(parents=True, exist_ok=True)

    (assets / "logo.png").write_bytes(decode_asset(manifest[LOGO_ID]))
    (assets / "app-preview.png").write_bytes(decode_asset(manifest[PREVIEW_ID]))
    for asset_id, filename in FONT_IDS.items():
        (fonts / filename).write_bytes(decode_asset(manifest[asset_id]))

    licence = re.search(r"<!--(.*?)-->", html, re.DOTALL)
    if licence:
        text = (
            "Fonts bundled with the Oblique Docs website:\n"
            "  * Bricolage Grotesque (weight 800)\n"
            "  * Instrument Sans (weights 400-700)\n\n"
            "Licence notices:\n"
            + licence.group(1).strip()
            + "\n"
        )
        (fonts / "OFL.txt").write_text(text, encoding="utf-8")
        template = template.replace("<head>", "<head>\n<!--\n" + licence.group(1).strip() + "\n-->", 1)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(template, encoding="utf-8")

    # Sanity-check the result.
    check = OUTPUT.read_text(encoding="utf-8")
    assert f'href="{DOWNLOAD_URL}"' in check
    assert f'href="{PRIVACY_URL}"' in check
    assert SCROLLBAR_CSS in check
    assert "__bundler_placeholder" not in check
    assert "dl-cli" not in check
    assert ".dl-modal::-webkit-scrollbar" in check
    for asset_id in asset_urls:
        assert asset_id not in check, f"Unresolved asset UUID {asset_id}"

    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size:,} bytes)")
    print(f"  download links updated: {download_count} -> {DOWNLOAD_URL}")
    print(f"  privacy link updated:   {privacy_count} -> {PRIVACY_URL}")
    print("  hidden scrollbar CSS added (page + download modal)")
    print("  removed CLI install section from download modal")
    print("  unpacked static HTML & assets (removed JS bundler loading screen)")


if __name__ == "__main__":
    main()
