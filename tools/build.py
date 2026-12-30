#!/usr/bin/env python3
"""Site builder for kevinpro93.github.io. Standard library only; run from anywhere.

    python3 tools/build.py                 rebuild everything that depends on data/games.json
    python3 tools/build.py check           also confirm every released game's App Store ID is live
    python3 tools/build.py release SLUG --app-id 1234567890
                                           mark a game as released (after Apple approves it):
                                           looks the ID up on the App Store, copies the real release
                                           date, price, size and age rating into data/games.json,
                                           then rebuilds. Refuses an ID that doesn't resolve.

What gets rebuilt
  * Regions in every .html file between  <!-- build:NAME args -->  and  <!-- /build -->
    (download buttons, Smart App Banner, structured data, home page cards, footers ...).
    Everything outside a region is hand-written and never touched.
  * llms.txt, llms-full.txt and sitemap.xml (whole files).

Regions
  banner SLUG                     Smart App Banner meta tag (empty until the game is released)
  cta SLUG KIND CT [lazy]         download control; KIND = header | badge | button | link | support-card
                                  CT = App Store campaign token for App Analytics (e.g. web-hero)
  media-note SLUG [page]          "shows version X, coming in the next update"; empty once that version is released
  copy SLUG KEY                   text that depends on the version: games.json's copy.KEY "before" until the App Store
                                  has mediaVersion, "after" once it does
  chips SLUG                      "at a glance" chips; once released, the first one shows the price
  status-line SLUG                one sentence saying where to get the game, or that it's coming soon
  faq-availability SLUG           the FAQ entry about downloading / release
  faq-jsonld SLUG                 FAQPage structured data, generated from the page's visible FAQ
  game-jsonld SLUG                VideoGame + breadcrumb structured data for a game page
  home-jsonld                     WebSite + Person + list of games for the home page
  game-cards                      the home page's posters, one per game
  toc                             contents list made from the page's <h2 id="...">
  help-list                       support and privacy links for every game
  footer                          the site-wide footer
"""
import hashlib
import html
import json
import os
import re
import subprocess
import time
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "games.json")
REGION = re.compile(r"<!-- build:([a-z-]+)((?: [^\s>]+)*) -->(.*?)<!-- /build -->", re.S)
STATUSES = ("available", "coming-soon")


def load():
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def esc(s):
    return html.escape(str(s), quote=True)


class Site:
    def __init__(self, data):
        self.d = data
        self.s = data["site"]
        self.url = self.s["url"].rstrip("/")
        self.games = data["games"]
        self.by_slug = {g["slug"]: g for g in self.games}
        for g in self.games:
            if g["status"] not in STATUSES:
                sys.exit(f"{g['slug']}: status must be one of {STATUSES}")
            if g["status"] == "available":
                for k in ("appStoreId", "releaseDate", "price"):
                    if not g.get(k):
                        sys.exit(f"{g['slug']} is 'available' but has no {k}. Use: build.py release {g['slug']} --app-id ...")
                if not str(g["appStoreId"]).isdigit():
                    sys.exit(f"{g['slug']}: appStoreId must be the numeric App Store ID")

    def game(self, slug):
        if slug not in self.by_slug:
            sys.exit(f"unknown game slug in a build region: {slug}")
        return self.by_slug[slug]

    # ---------- URLs ----------
    def abs(self, p):
        return self.url + p if p.startswith("/") else p

    def store_url(self, g):
        return f"https://apps.apple.com/app/{g['appStoreSlug']}/id{g['appStoreId']}"

    def store_link(self, g, ct):
        """Campaign link for App Analytics, HTML-escaped for an href."""
        return esc(f"{self.store_url(g)}?pt={self.s['appStoreProviderToken']}&ct={ct}&mt=8")

    @staticmethod
    def live(g):
        return g["status"] == "available"

    # ---------- small renderers ----------
    def picture(self, base, alt, sizes, lazy=True, w=420, h=913, cls="", wide=840):
        lz = ' loading="lazy" decoding="async"' if lazy else ""
        c = f' class="{cls}"' if cls else ""
        return (f'<picture><source type="image/avif" srcset="{base}-420.avif 420w, {base}-{wide}.avif {wide}w" sizes="{sizes}">'
                f'<img{c} src="{base}-420.jpg" srcset="{base}-420.jpg 420w, {base}-{wide}.jpg {wide}w" sizes="{sizes}" '
                f'width="{w}" height="{h}"{lz} alt="{esc(alt)}"></picture>')

    def icon(self, g, size=64, lazy=True):
        lz = ' loading="lazy" decoding="async"' if lazy else ""
        b = g["iconSmall"]
        return (f'<picture><source type="image/avif" srcset="{b}.avif"><img src="{b}.jpg" width="{size}" height="{size}"{lz} '
                f'alt="{esc(g["name"])} app icon"></picture>')

    def soon_pill(self, g, extra=""):
        return f'<span class="status-pill"{extra}><span class="dot" aria-hidden="true"></span>Coming soon to iPhone</span>'

    # ---------- regions ----------
    def r_banner(self, slug):
        g = self.game(slug)
        return f'<meta name="apple-itunes-app" content="app-id={g["appStoreId"]}">' if self.live(g) else ""

    def r_cta(self, slug, kind, ct, *flags):
        g = self.game(slug)
        lazy = ' loading="lazy"' if "lazy" in flags else ""
        name = esc(g["name"])
        if self.live(g):
            href = self.store_link(g, ct)
            cta_word = "Get it free" if g["price"] == "Free" else "Get it on the App Store"
            if kind == "header":
                return f'<a class="head-cta" href="{href}" data-cta="{ct[4:] if ct.startswith("web-") else ct}">{cta_word}</a>'
            if kind == "badge":
                return (f'<a class="badge-link" href="{href}" data-cta="{ct[4:] if ct.startswith("web-") else ct}">\n'
                        f'          <img src="/assets/app-store-badge.svg" width="168" height="56"{lazy} alt="Download {name} on the App Store">\n'
                        f'        </a>')
            if kind == "button":
                label = esc(g.get("ctaButton", "Download on the App Store"))
                return f'<a class="wood-btn" href="{href}" data-cta="{ct[4:] if ct.startswith("web-") else ct}">{label}</a>'
            if kind == "link":
                return f'<a href="{href}" data-cta="{ct[4:] if ct.startswith("web-") else ct}">Apple App Store</a>'
            if kind == "support-card":
                return (f'<div class="doc-cta wood">\n  <p>Don\'t have the game yet? {name} is {"free" if g["price"] == "Free" else "available"} on the App Store.</p>\n'
                        f'  <a class="badge-link" href="{href}" data-cta="{ct[4:] if ct.startswith("web-") else ct}"><img src="/assets/app-store-badge.svg" width="150" height="50" style="height:50px" loading="lazy" alt="Download {name} on the App Store"></a>\n</div>')
        else:
            if kind == "header":
                return '<span class="head-cta is-soon">Coming soon</span>'
            if kind == "badge":
                return self.soon_pill(g)
            if kind == "button":
                return '<span class="wood-btn is-soon">Coming soon to iPhone</span>'
            if kind == "link":
                return "the App Store once it launches"
            if kind == "support-card":
                return (f'<div class="doc-cta wood">\n  <p>{name} is coming soon to iPhone. It isn\'t on the App Store yet; '
                        f'the download link will appear on the <a href="{g["path"]}">{name} page</a> when it launches.</p>\n</div>')
        sys.exit(f"unknown cta kind: {kind}")

    @staticmethod
    def ahead(g):
        """True while the site already shows a version the App Store doesn't have yet."""
        num = lambda v: [int(x) for x in re.findall(r"\d+", v or "0")]
        return num(g.get("mediaVersion")) > num(g["version"])

    def r_copy(self, slug, key):
        g = self.game(slug)
        if key not in g.get("copy", {}):
            sys.exit(f"{slug}: no copy.{key} in games.json")
        return g["copy"][key]["before" if self.ahead(g) else "after"]

    def r_media_note(self, slug, scope="one"):
        """The video and some pictures can be ahead of the App Store: say so until games.json's version catches up."""
        g = self.game(slug)
        if not self.ahead(g):
            return ""
        lead = "The video and pictures on this page show" if scope == "page" else "Shows"
        return f'<p class="media-note">{lead} version {esc(g["mediaVersion"])}, coming in the next update.</p>'

    def r_chips(self, slug):
        g = self.game(slug)
        # released: lead with the price; coming soon: the status pill already says so
        items = ([g["price"]] if self.live(g) else []) + g.get("chips", [])
        return "".join(f"<li>{esc(c)}</li>" for c in items)

    def r_status_line(self, slug):
        g = self.game(slug)
        if self.live(g):
            price = "Free" if g["price"] == "Free" else "Available"
            return f"{price} on the App Store for {esc(g['platform'])}."
        return f"Coming soon to {esc(g['platform'])}. It isn't on the App Store yet, and there's no release date to announce."

    def r_faq_availability(self, slug):
        g = self.game(slug)
        name = esc(g["name"])
        if self.live(g):
            href = self.store_link(g, "web-faq")
            return (f'<article>\n          <h3>Where can I download {name}?</h3>\n'
                    f'          <p>Download it {"free " if g["price"] == "Free" else ""}from the <a href="{href}" data-cta="faq">Apple App Store</a>. '
                    f'The App Store is the only official place to get it.</p>\n        </article>')
        return (f'<article>\n          <h3>When is {name} coming out?</h3>\n'
                f'          <p>{name} is coming soon to iPhone. It isn\'t on the App Store yet and there\'s no release date to announce. '
                f'When it launches, the download link will appear on this page. The App Store will be the only official place to get it.</p>\n        </article>')

    def person(self):
        return {"@type": "Person", "@id": f"{self.url}/#developer", "name": self.s["developer"],
                "url": f"{self.url}/", "email": self.s["email"], "description": "Pharmacist turned indie game developer, making games for iPhone."}

    def game_entity(self, g):
        e = {
            "@type": ["VideoGame", "MobileApplication"],
            "@id": f"{self.url}{g['path']}#game",
            "name": g["name"],
            "url": f"{self.url}{g['path']}",
            "description": g["description"],
            "image": self.abs(g["icon"]),
            "screenshot": [self.abs(s) for s in g["screenshots"]],
            "applicationCategory": "GameApplication",
            "applicationSubCategory": g["applicationSubCategory"],
            "genre": g["genre"],
            "gamePlatform": g["platform"],
            "operatingSystem": g["operatingSystem"],
            "playMode": "SinglePlayer",
            "numberOfPlayers": {"@type": "QuantitativeValue", "value": 1},
            "softwareVersion": g["version"],
            "inLanguage": "en",
            "author": {"@id": f"{self.url}/#developer"},
            "publisher": {"@id": f"{self.url}/#developer"},
            "keywords": g["keywords"],
        }
        if g.get("video"):
            v = g["video"]
            e["trailer"] = {"@type": "VideoObject", "name": f"{g['name']} gameplay", "description": v["description"],
                            "thumbnailUrl": self.abs(v["poster"]), "contentUrl": self.abs(v["src"]),
                            "duration": v["duration"], "uploadDate": v["uploadDate"]}
        if self.live(g):
            store = self.store_url(g)
            e.update({
                "datePublished": g["releaseDate"],
                "installUrl": store,
                "downloadUrl": store,
                "sameAs": [store],
                "offers": {"@type": "Offer", "price": g["priceValue"], "priceCurrency": g["priceCurrency"],
                           "availability": "https://schema.org/InStock", "url": store,
                           **({"category": "free"} if g["price"] == "Free" else {})},
            })
            if g["price"] == "Free":
                e["isAccessibleForFree"] = True
            if g.get("fileSize"):
                e["fileSize"] = g["fileSize"]
            if g.get("contentRating"):
                e["contentRating"] = g["contentRating"]
        return e

    def ld(self, obj):
        return ('<script type="application/ld+json">\n' + json.dumps(obj, indent=2, ensure_ascii=False) + "\n</script>")

    def r_game_jsonld(self, slug):
        g = self.game(slug)
        crumbs = {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Games", "item": f"{self.url}/"},
            {"@type": "ListItem", "position": 2, "name": g["name"], "item": f"{self.url}{g['path']}"}]}
        return self.ld({"@context": "https://schema.org", "@graph": [self.person(), self.game_entity(g), crumbs]})

    def r_home_jsonld(self):
        website = {"@type": "WebSite", "@id": f"{self.url}/#website", "url": f"{self.url}/",
                   "name": f"{self.s['developer']} – {self.s['tagline']}", "inLanguage": "en",
                   "publisher": {"@id": f"{self.url}/#developer"}}
        items = {"@type": "ItemList", "name": "Games", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "url": f"{self.url}{g['path']}", "name": g["name"]}
            for i, g in enumerate(self.games)]}
        return self.ld({"@context": "https://schema.org", "@graph": [website, self.person(), items]})

    def r_game_cards(self):
        """The home page's posters: one per game, in the game's own colours."""
        out = []
        for i, g in enumerate(self.games):
            name = esc(g["name"])
            if self.live(g):
                action = (f'<a class="badge-link" href="{self.store_link(g, "web-home")}" data-cta="home">'
                          f'<img src="/assets/app-store-badge.svg" width="168" height="56" alt="Download {name} on the App Store"></a>')
            else:
                action = self.soon_pill(g)
            mark = " ".join(f"<span>{esc(w)}</span>" for w in g["wordmark"])
            pic = self.picture(g["cardImage"], g["cardImageAlt"], "(min-width: 861px) 270px, 230px", lazy=i > 0, wide=g.get("cardImageWide", 840))
            out.append(f'''<article class="poster theme-{esc(g["slug"])}">
        <div class="hero-ground" aria-hidden="true"></div>
        <h2 class="wordmark"><a href="{g["path"]}">{mark}</a></h2>
        <p class="tagline">{esc(g["tagline"])}</p>
        <p class="pitch">{esc(g["pitch"])}</p>
        <div class="cta-row">{action}<a class="wood-btn" href="{g["path"]}">See the game<span class="visually-hidden">: {name}</span></a></div>
        {self.r_media_note(g["slug"])}
        <a class="phone" href="{g["path"]}" tabindex="-1" aria-hidden="true">{pic}</a>
      </article>''')
        return "\n      ".join(out)

    def r_help_list(self):
        rows = [f'<li>{self.icon(g, 48)}<strong>{esc(g["name"])}</strong><span><a href="{g["support"]}">Support</a> · <a href="{g["privacy"]}">Privacy policy</a></span></li>'
                for g in self.games]
        return "\n          ".join(rows)

    @staticmethod
    def toc(doc):
        """Contents list for a long page: every <h2 id="..."> in it."""
        rows = re.findall(r'<h2 id="([\w-]+)">(.*?)</h2>', doc, re.S)
        return ('<nav class="toc" aria-label="On this page"><p>On this page</p><ul>'
                + "".join(f'<li><a href="#{i}">{t}</a></li>' for i, t in rows) + "</ul></nav>")

    def r_footer(self):
        games = []
        for g in self.games:
            extra = (f' · <a href="{self.store_link(g, "web-footer")}" data-cta="footer">App Store</a>' if self.live(g)
                     else ' <span class="soon">(coming soon)</span>')
            games.append(f'<li><a href="{g["path"]}">{esc(g["name"])}</a>{extra}</li>')
        help_ = [f'<li>{esc(g["name"])}: <a href="{g["support"]}">Support</a> · <a href="{g["privacy"]}">Privacy</a></li>' for g in self.games]
        return f'''<footer class="site-foot">
  <div class="wrap">
    <div class="cols">
      <div>
        <p><a class="foot-brand" href="/">{esc(self.s["developer"])}</a></p>
        <p>{esc(self.s["tagline"])}.</p>
        <p>Contact: <a href="mailto:{esc(self.s["email"])}">{esc(self.s["email"])}</a></p>
      </div>
      <nav aria-label="Games">
        <p class="foot-h">Games</p>
        <ul>
          {chr(10).join("          " + x for x in games).lstrip()}
        </ul>
      </nav>
      <nav aria-label="Help">
        <p class="foot-h">Help</p>
        <ul>
          {chr(10).join("          " + x for x in help_).lstrip()}
        </ul>
      </nav>
    </div>
    <small>© {esc(self.s["copyrightYear"])} {esc(self.s["developer"])}. Apple, the Apple logo, iPhone and Game Center are trademarks of Apple Inc. App Store is a service mark of Apple Inc.</small>
  </div>
</footer>'''

    # ---------- FAQ structured data from the visible FAQ ----------
    @staticmethod
    def text_of(fragment):
        t = re.sub(r"<[^>]+>", "", fragment)
        t = html.unescape(t)
        return re.sub(r"\s+", " ", t).strip()

    def faq_from_html(self, doc):
        m = re.search(r'<div class="faq">(.*?)\n      </div>', doc, re.S)
        if not m:
            sys.exit("faq-jsonld: no <div class=\"faq\"> block found on the page")
        qa = []
        for art in re.findall(r"<article>(.*?)</article>", m.group(1), re.S):
            q = re.search(r"<h3>(.*?)</h3>", art, re.S)
            ps = re.findall(r"<p>(.*?)</p>", art, re.S)
            if q and ps:
                qa.append({"@type": "Question", "name": self.text_of(q.group(1)),
                           "acceptedAnswer": {"@type": "Answer", "text": " ".join(self.text_of(p) for p in ps)}})
        return qa

    def r_faq_jsonld(self, slug, doc):
        g = self.game(slug)
        return self.ld({"@context": "https://schema.org", "@type": "FAQPage", "@id": f"{self.url}{g['path']}#faq",
                        "mainEntity": self.faq_from_html(doc)})

    # ---------- page processing ----------
    def render(self, name, args, doc):
        fn = getattr(self, "r_" + name.replace("-", "_"), None)
        if fn is None:
            sys.exit(f"unknown build region: {name}")
        return fn(*args)

    def process(self, doc):
        def sub(m, defer):
            name, args = m.group(1), m.group(2).split()
            if (name in ("faq-jsonld", "toc")) != defer:
                return m.group(0)
            if name == "toc":
                body = self.toc(doc_now[0])
            else:
                body = self.r_faq_jsonld(args[0], doc_now[0]) if defer else self.render(name, args, None)
            return f"<!-- build:{name}{m.group(2)} -->{body}<!-- /build -->"
        doc_now = [doc]
        doc_now[0] = REGION.sub(lambda m: sub(m, False), doc_now[0])   # everything except FAQ data
        doc_now[0] = REGION.sub(lambda m: sub(m, True), doc_now[0])    # then FAQ data from the rendered FAQ
        return doc_now[0]

    # ---------- generated files ----------
    def llms_txt(self):
        s = self.s
        lines = [f"# {s['developer']}: {s['tagline']}", "",
                 f"> Official website of {s['developer']}, an independent developer of games for iPhone. "
                 + " ".join(f"{g['name']}: {g['summary']}" for g in self.games), "",
                 "Facts below are verified against each game's code and, for released games, its App Store listing."
                 + ("" if all(self.live(g) for g in self.games) else
                    " A game marked \"coming soon\" is not on the App Store yet and has no announced release date."), ""]
        for g in self.games:
            lines.append(f"## {g['name']}")
            lines.append("")
            if self.live(g):
                lines.append(f"Status: available on the App Store (App Store ID {g['appStoreId']}), released {g['releaseDate']}.")
            else:
                lines.append("Status: coming soon to iPhone. Not on the App Store yet; no release date announced. There is no download link yet.")
            lines.append("")
            lines += [f"- {x}" for x in g["llms"]]
            lines.append("")
            if self.live(g):
                lines.append(f"- [Download on the App Store]({self.store_url(g)}): the only official download")
            lines.append(f"- [{g['name']} official page]({self.url}{g['path']}): gameplay, screenshots and FAQ")
            lines.append(f"- [{g['name']} support]({self.url}{g['support']})")
            lines.append(f"- [{g['name']} privacy policy]({self.url}{g['privacy']})")
            lines.append(f"- [{g['name']} fact sheet]({self.url}{g['facts']}): full plain-text details")
            lines.append("")
        lines += ["## Developer", "",
                  f"- {s['developer']}, a pharmacist turned indie game developer. Contact: {s['email']}",
                  f"- [All games]({self.url}/)", "",
                  "## Optional", "",
                  f"- [Full fact sheets for every game]({self.url}/llms-full.txt)", ""]
        return "\n".join(lines)

    def llms_full(self):
        parts = [f"# {self.s['developer']}: full fact sheets", "",
                 f"> Plain-text reference for every game by {self.s['developer']}. Short summary: {self.url}/llms.txt", ""]
        for g in self.games:
            with open(os.path.join(ROOT, g["facts"].lstrip("/")), encoding="utf-8") as f:
                body = f.read().strip()
            status = (f"Status: available on the App Store since {g['releaseDate']}: {self.store_url(g)}" if self.live(g)
                      else "Status: coming soon to iPhone. Not on the App Store yet; no release date announced; no download link yet.")
            title, _, rest = body.partition("\n")
            parts += ["---", "", title, "", status, rest, ""]
        return "\n".join(parts)

    def lastmod(self, rel):
        f = os.path.join(ROOT, rel)
        dirty = subprocess.run(["git", "status", "--porcelain", "--", rel], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        if not dirty:
            d = subprocess.run(["git", "log", "-1", "--format=%cs", "--", rel], cwd=ROOT, capture_output=True, text=True).stdout.strip()
            if d:
                return d
        return date.today().isoformat() if os.path.exists(f) else None

    def sitemap(self):
        pages = [("/", "index.html", [])]
        for g in self.games:
            pages.append((g["path"], g["path"].lstrip("/") + "index.html", g["screenshots"]))
            pages.append((g["support"], g["support"].lstrip("/"), []))
            pages.append((g["privacy"], g["privacy"].lstrip("/"), []))
        out = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">']
        for loc, rel, imgs in pages:
            if not os.path.exists(os.path.join(ROOT, rel)):
                sys.exit(f"sitemap: {rel} does not exist")
            out.append("  <url>")
            out.append(f"    <loc>{esc(self.url + loc)}</loc>")
            lm = self.lastmod(rel)
            if lm:
                out.append(f"    <lastmod>{lm}</lastmod>")
            for i in imgs:
                out.append(f"    <image:image><image:loc>{esc(self.abs(i))}</image:loc></image:image>")
            out.append("  </url>")
        out.append("</urlset>")
        return "\n".join(out) + "\n"


def html_files():
    for dp, dn, fn in os.walk(ROOT):
        dn[:] = [d for d in dn if not d.startswith(".") and d not in ("tools", "data")]
        for f in fn:
            if f.endswith(".html"):
                yield os.path.join(dp, f)


def stamp(rel):
    with open(os.path.join(ROOT, rel), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:8]


def build():
    site = Site(load())
    changed = []
    for p in sorted(html_files()):
        with open(p, encoding="utf-8") as f:
            doc = f.read()
        if "<!-- build:" not in doc:
            continue
        new = re.sub(r'"/(style\.css|assets/gameplay\.js)(?:\?v=\w+)?"', lambda m: f'"/{m[1]}?v={stamp(m[1])}"', site.process(doc))
        if new != doc:
            with open(p, "w", encoding="utf-8") as f:
                f.write(new)
            changed.append(os.path.relpath(p, ROOT))
    for rel, content in (("llms.txt", site.llms_txt()), ("llms-full.txt", site.llms_full())):
        p = os.path.join(ROOT, rel)
        old = open(p, encoding="utf-8").read() if os.path.exists(p) else ""
        if old != content:
            open(p, "w", encoding="utf-8").write(content)
            changed.append(rel)
    sm = site.sitemap()   # after the pages, so lastmod sees today's edits
    p = os.path.join(ROOT, "sitemap.xml")
    if (open(p, encoding="utf-8").read() if os.path.exists(p) else "") != sm:
        open(p, "w", encoding="utf-8").write(sm)
        changed.append("sitemap.xml")
    print("updated: " + (", ".join(changed) if changed else "nothing (already up to date)"))
    for g in site.games:
        print(f"  {g['name']}: {g['status']}" + (f" (App Store ID {g['appStoreId']})" if site.live(g) else ""))


def lookup(app_id):
    for country in ("us", "ca", "gb", "au"):
        # cache-buster: Apple's lookup is CDN-cached and can serve a previous version for hours
        url = f"https://itunes.apple.com/lookup?id={app_id}&country={country}&nc={int(time.time())}"
        # curl, because urllib can hang past its own timeout on some networks
        r = subprocess.run(["curl", "-sS", "--fail", "--max-time", "20", url], capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"Could not reach the App Store ({r.stderr.strip()}). Nothing changed.")
        d = json.loads(r.stdout)
        if d.get("resultCount"):
            return d["results"][0], country
    return None, None


def check():
    site = Site(load())
    ok = True
    for g in site.games:
        if not site.live(g):
            print(f"  {g['name']}: coming soon (no store link published)")
            continue
        res, c = lookup(g["appStoreId"])
        if not res:
            ok = False
            print(f"  {g['name']}: App Store ID {g['appStoreId']} NOT FOUND")
        else:
            print(f"  {g['name']}: live on the App Store ({c}): {res['trackName']}")
    if not ok:
        sys.exit(1)


def release(slug, app_id, force=False):
    data = load()
    g = next((x for x in data["games"] if x["slug"] == slug), None)
    if not g:
        sys.exit(f"no game with slug {slug}")
    if not app_id.isdigit():
        sys.exit("--app-id must be the numeric App Store ID (the number after 'id' in the App Store URL)")
    res, country = lookup(app_id)
    if not res:
        sys.exit(f"App Store ID {app_id} is not live on the App Store yet (checked US, CA, GB, AU). Nothing changed.\n"
                 "Run this again once the game shows up on the App Store.")
    if g["name"].lower() not in res["trackName"].lower() and not force:
        sys.exit(f"App Store ID {app_id} is '{res['trackName']}', not '{g['name']}'. Nothing changed. (Use --force if the name really differs.)")
    price = float(res.get("price") or 0)
    size = res.get("fileSizeBytes")
    g.update({
        "status": "available",
        "appStoreId": str(app_id),
        "releaseDate": res["releaseDate"][:10],
        "version": res.get("version", g.get("version")),
        "price": "Free" if price == 0 else res.get("formattedPrice"),
        "priceValue": "0" if price == 0 else str(price),
        "priceCurrency": res.get("currency"),
        "fileSize": f"{int(size) / 1e6:.1f} MB" if size else g.get("fileSize"),
        # the lookup still reports the old age bands (12+ where the store page shows 13+): keep a rating already set by hand
        "contentRating": g.get("contentRating") or res.get("trackContentRating") or res.get("contentAdvisoryRating"),
        "operatingSystem": f"iOS {res['minimumOsVersion']} or later" if res.get("minimumOsVersion") else g["operatingSystem"],
    })
    g["chips"] = [g["fileSize"] if re.fullmatch(r"[\d.]+ MB", c) else c for c in g.get("chips", [])]
    with open(DATA, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"{g['name']} found on the App Store ({country}): {res['trackName']}, released {g['releaseDate']}, {g['price']}.")
    build()
    print("\nNext: review the changes (git diff), then commit and push. Hand-written text that mentions\n"
          "'coming soon' outside the generated regions is listed below, if any:")
    for p in html_files():
        if f"/{slug}/" in p.replace(os.sep, "/") + "/" or os.path.basename(os.path.dirname(p)) == slug:
            doc = REGION.sub("", open(p, encoding="utf-8").read())
            for i, line in enumerate(doc.splitlines(), 1):
                if re.search(r"coming soon|not on the app store", line, re.I):
                    print(f"  {os.path.relpath(p, ROOT)}:{i}: {line.strip()[:120]}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] == "build":
        build()
    elif a[0] == "check":
        build()
        check()
    elif a[0] == "release" and len(a) >= 2 and "--app-id" in a:
        release(a[1], a[a.index("--app-id") + 1], force="--force" in a)
    else:
        print(__doc__)
        sys.exit(2)
