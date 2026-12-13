#!/usr/bin/env python3
"""Generate the use-case pages, in every language, from content/uses/*.json.

The landing page answers "what is Provaro". These answer the question people
actually type into a search box — "punch list app", "Mängelliste",
"fotorapport" — one page per job, each linking back to its landing page and
across to its neighbours.

    tools/build-uses.py          write /<slug>/, /uses/, /<lang>/<slug>/,
                                 /<lang>/uses/ and the use-case block of
                                 sitemap.xml
    tools/build-uses.py --check  fail if any of those is not what it would write

A page with a `template` block also offers a free printable blank form; its
PDF is drawn by tools/build-templates.py, which needs a run of its own.

content/uses/en.json is the source; content/uses/<lang>.json is its
translation, checked for shape by tools/check-uses-catalogue.py. Every
language listed in tools/build-i18n.py must have one — a page that exists in
English only would sit in the sitemap with a broken set of hreflang
alternates.

The per-language facts — storefront, campaign token, badge, price — come from
the same table and the same files as the landing pages, so a use-case page in
/de/ sends a German reader to the German storefront at the German price.
"""

import argparse
import datetime
import html
import importlib.util
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content" / "uses"
PRICING = ROOT / "assets" / "data" / "pricing.json"
SITEMAP = ROOT / "sitemap.xml"
LLMS = ROOT / "llms.txt"
SITE = "https://provaro.12f.dk"
STORE = "https://apps.apple.com/{store}/app/provaro-job-photo-reports/id6800068309"
BEGIN = "  <!-- uses:begin — written by tools/build-uses.py, do not edit by hand -->"
END = "  <!-- uses:end -->"

_spec = importlib.util.spec_from_file_location("build_i18n", ROOT / "tools" / "build-i18n.py")
_i18n = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_i18n)
LANGS = [_i18n.ENGLISH] + [_i18n.LANGUAGES[k] for k in
                           ("da", "de", "es", "fr", "it", "ja", "nl", "pl", "pt-br")]

TICK = ('<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 6L9 17l-5-5" '
        'fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>')
CHEVRON = ('<svg width="10" height="10" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6" '
           'fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>')

UMAMI = """<script>
(function(){var H="provaro.12f.dk",d=document;if(location.hostname===H||location.hostname==="www."+H){var s=d.createElement("script");s.src="https://umami.robert-jensen.dk/script.js";s.defer=true;s.dataset.websiteId="007e0c65-405a-4881-99a3-ca9bb0895715";s.dataset.performance="true";d.head.appendChild(s);}})();
</script>
  <script src="/assets/js/track.js" data-store-prop="placement" defer></script>"""

SCROLL = """<script>
(function () {
  var header = document.getElementById('site-header');
  var onScroll = function () { header.classList.toggle('is-stuck', window.scrollY > 24); };
  onScroll();
  window.addEventListener('scroll', onScroll, { passive: true });
})();
</script>"""


def esc(s):
    return html.escape(s, quote=True)


def prefix(lang):
    return f"/{lang['dirname']}/" if lang["dirname"] else "/"


def badge(lang):
    name = f"appstore-badge-{lang['dirname']}.svg" if lang["dirname"] else "appstore-badge.svg"
    svg = (ROOT / "assets" / "img" / name).read_text(encoding="utf-8")
    m = re.search(r'<svg[^>]*\bwidth="([\d.]+)"[^>]*\bheight="([\d.]+)"', svg)
    width = round(float(m.group(1)) * 40 / float(m.group(2))) if m else 120
    return name, width


class Page:
    """Everything a template needs to know about one language."""

    def __init__(self, lang, cat, pricing):
        self.lang, self.cat, self.ui = lang, cat, cat["ui"]
        self.pro = pricing["storefronts"][lang["primary"]]["pro"]
        self.badge, self.badge_w = badge(lang)
        self.by_slug = {p["slug"]: p for p in cat["pages"]}

    def fill(self, s):
        return s.replace("{pro}", self.pro)

    def store(self, ct):
        token = "site-provaro" + (f"-{self.lang['dirname']}" if self.lang["dirname"] else "") + f"-{ct}"
        assert len(token) <= 40, token
        return STORE.format(store=self.lang["store"]) + f"?pt=127521693&amp;ct={token}&amp;mt=8"

    def badge_link(self, ct):
        return (f'<a data-umami-event="appstore-click" data-umami-event-placement="cta" class="appstore" '
                f'href="{self.store(ct)}" target="_blank" rel="noopener">\n'
                f'            <img src="/assets/img/{self.badge}" alt="{esc(self.ui["badge_alt"])}" '
                f'width="{self.badge_w}" height="40" />\n          </a>')


def alternates(rel, langs):
    """hreflang links for the page at `rel` (e.g. 'uses/'), every language plus x-default."""
    out = [f'  <link rel="alternate" hreflang="x-default" href="{SITE}/{rel}" />']
    out += [f'  <link rel="alternate" hreflang="{l["tag"]}" href="{SITE}{prefix(l)}{rel}" />' for l in langs]
    return "\n".join(out)


def langpick(pg, rel, langs):
    current = ' aria-current="true"'
    links = "\n".join(
        f'          <a href="{prefix(l)}{rel}" hreflang="{l["tag"]}" lang="{l["tag"]}"'
        f'{current if l is pg.lang else ""}>{l["name"]}</a>' for l in langs)
    aria = esc(pg.ui["lang_aria"])
    return f"""      <details class="lang-pick" translate="no">
        <summary aria-label="{aria}"><span class="lang-face">{pg.lang['code']}{CHEVRON}</span></summary>
        <nav class="lang-menu" aria-label="{aria}">
{links}
        </nav>
      </details>"""


def head(pg, title, description, rel, ld, langs):
    url = f"{SITE}{prefix(pg.lang)}{rel}"
    return f"""<!doctype html>
<html lang="{pg.lang['tag']}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(description)}" />
  <link rel="canonical" href="{url}" />
{alternates(rel, langs)}
  <meta name="theme-color" content="#0A1D3A" />
  <link rel="icon" href="/assets/img/favicon.png" type="image/png" />
  <link rel="apple-touch-icon" href="/assets/img/apple-touch-icon.png" />
  <link rel="preload" href="/assets/fonts/archivo-400_800-latin.woff2" as="font" type="font/woff2" crossorigin />
  <link rel="stylesheet" href="/css/styles.css?v=2026-08-27a" />
  <link rel="stylesheet" href="/css/uses.css?v=2026-11-28c" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="Provaro" />
  <meta property="og:locale" content="{pg.lang['locale']}" />
  <meta property="og:title" content="{esc(title)}" />
  <meta property="og:description" content="{esc(description)}" />
  <meta property="og:url" content="{url}" />
  <meta property="og:image" content="{SITE}/assets/og/og-image.png" />
  <meta name="twitter:card" content="summary_large_image" />
  {UMAMI}
  <script type="application/ld+json">
{json.dumps(ld, ensure_ascii=False, indent=2)}
  </script>
</head>"""


def header(pg, ct, rel, langs):
    ui, home = pg.ui, prefix(pg.lang)
    return f"""<body>
  <header class="site-header" id="site-header">
    <div class="wrap header-inner">
      <a class="brand" href="{home}" translate="no">
        <img src="/assets/img/logo.png" alt="" width="30" height="30" />
        <span class="brand-name">Provaro</span>
      </a>
      <nav class="site-nav" aria-label="{esc(ui['sections_aria'])}">
        <a href="{home}#how">{esc(ui['nav_how'])}</a>
        <a href="{home}#report">{esc(ui['nav_report'])}</a>
        <a href="{home}#pricing">{esc(ui['nav_pricing'])}</a>
        <a href="{home}uses/">{esc(ui['nav_uses'])}</a>
      </nav>
{langpick(pg, rel, langs)}
      <a data-umami-event="appstore-click" data-umami-event-placement="nav" class="header-cta" href="{pg.store(ct)}" target="_blank" rel="noopener">{esc(ui['cta_start'])}</a>
    </div>
  </header>
"""


def hero(pg, eyebrow, h1, lede, ct, second, shot):
    lines = " ".join(f'<span class="ln">{esc(l)}</span>' for l in h1)
    ticks = "\n".join(f"          <li>{TICK} {esc(t)}</li>" for t in pg.ui["ticks"])
    return f"""  <main id="top">
    <section class="hero uses-hero">
      <div class="wrap hero-inner">
        <div>
          <p class="eyebrow">{esc(eyebrow)}</p>
          <h1>{lines}</h1>
          <p class="lede">{esc(lede)}</p>
          <div class="actions">
          {pg.badge_link(ct)}
            {second}
          </div>
          <ul class="hero-ticks">
{ticks}
          </ul>
        </div>
        <figure class="uses-shot">
          <img src="/assets/screens/iphone/framed/{shot}.webp" alt="{esc(pg.ui['shot_alt'][shot])}" width="800" height="1606" fetchpriority="high" />
        </figure>
      </div>
    </section>
"""


def close(pg, ct):
    ui, home = pg.ui, prefix(pg.lang)
    return f"""    <section class="section on-dark">
      <div class="wrap close-inner">
        <div>
          <h2>{esc(ui['close_h2'])}</h2>
          <p class="lede">{esc(pg.fill(ui['close_lede']))}</p>
        </div>
        <div class="close-actions">
          {pg.badge_link(ct)}
          <p class="fineprint">{esc(ui['fineprint'])}</p>
        </div>
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <div class="wrap footer-inner">
      <div class="footer-brand">
        <span class="brand-name" translate="no">Provaro</span>
        <span class="footer-tag">{esc(ui['footer_tag'])}</span>
      </div>
      <nav class="footer-nav" aria-label="Footer">
        <a href="{home}">{esc(ui['footer_home'])}</a>
        <a href="{home}uses/">{esc(ui['nav_uses'])}</a>
        <a href="{home}#pricing">{esc(ui['nav_pricing'])}</a>
        <a href="{home}#faq">{esc(ui['footer_faq'])}</a>
        <a href="https://www.12f.dk/provaro/privacy-policy/">{esc(ui['footer_privacy'])}</a>
      </nav>
      <p class="copyright">&copy; 2026 <a href="https://www.12f.dk/">12F ApS</a> &middot; CVR 45362957 &middot; <a href="mailto:provaro@12f.dk">provaro@12f.dk</a></p>
    </div>
  </footer>
  {SCROLL}
</body>
</html>
"""


def card(pg, slug):
    p = pg.by_slug[slug]
    return (f'          <a class="uses-card" href="{prefix(pg.lang)}{slug}/"><span class="eyebrow">{esc(p["eyebrow"])}</span>'
            f'<span class="uses-card-text">{esc(p["card"])}</span></a>')


def use_page(pg, p, langs):
    ui, home = pg.ui, prefix(pg.lang)
    rel = f"{p['slug']}/"
    url = f"{SITE}{home}{rel}"
    ld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebPage", "name": p["title"], "url": url, "inLanguage": pg.lang["tag"],
             "description": p["description"],
             "about": {"@type": "MobileApplication", "name": "Provaro", "operatingSystem": "iOS",
                       "applicationCategory": "BusinessApplication", "url": f"{SITE}{home}"}},
            {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Provaro", "item": f"{SITE}{home}"},
                {"@type": "ListItem", "position": 2, "name": ui["nav_uses"], "item": f"{SITE}{home}uses/"},
                {"@type": "ListItem", "position": 3, "name": p["eyebrow"], "item": url}]},
            {"@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": f["q"],
                 "acceptedAnswer": {"@type": "Answer", "text": pg.fill(f["a"])}} for f in p["faq"]]},
        ],
    }
    second = (f'<a class="btn btn-line" href="/assets/provaro-sample-report.pdf" target="_blank" '
              f'rel="noopener">{esc(ui["sample"])}</a>')
    problem = "\n".join(f"          <p>{esc(x)}</p>" for x in p["problem"]["p"])
    steps = "\n".join(
        f'          <li class="uses-step"><span class="uses-num">{i}</span><div><h3>{esc(s["h3"])}</h3><p>{esc(s["p"])}</p></div></li>'
        for i, s in enumerate(p["steps"], 1))
    items = "\n".join(f"            <li>{esc(x)}</li>" for x in p["list"]["items"])
    faq = "\n".join(
        f"""          <details>
            <summary>{esc(f['q'])}</summary>
            <p>{esc(pg.fill(f['a']))}</p>
          </details>""" for f in p["faq"])
    related = "\n".join(card(pg, r) for r in p["related"])
    # A trade page lists its jobs here, under its own heading.
    rh = p.get("related_head", {"eyebrow": ui["related_eyebrow"], "h2": ui["related_h2"]})
    # The PDF itself is drawn by tools/build-templates.py from the same block.
    t = p.get("template")
    template = "" if not t else f"""
    <section class="section uses-template" id="template">
      <div class="wrap narrow prose-inner">
        <h2>{esc(t['h2'])}</h2>
        <p class="lede">{esc(t['intro'])}</p>
        <p><a class="btn btn-solid" data-umami-event="template-download" data-umami-event-page="{p['slug']}" href="{home}{rel}{t['file']}.pdf" download>{esc(t['link'])}</a></p>
        <p><small>{esc(t['fine'])}</small></p>
      </div>
    </section>
"""
    # A comparison page's table reuses the landing page's .versus styles.
    c = p.get("compare")
    compare = "" if not c else f"""
    <section class="section uses-compare" id="compare">
      <div class="wrap narrow prose-inner">
        <h2>{esc(c['h2'])}</h2>
        <p class="lede">{esc(c['intro'])}</p>
        <div class="versus">
          <table>
            <thead>
              <tr>
                <th scope="col"><span class="sr-only">{esc(c['cols'][0])}</span></th>
{chr(10).join(f'                <th scope="col">{esc(h)}</th>' for h in c['cols'][1:])}
              </tr>
            </thead>
            <tbody>
{chr(10).join('              <tr>' + f'<th scope="row">{esc(r[0])}</th>' + ''.join(f'<td>{esc(pg.fill(x))}</td>' for x in r[1:]) + '</tr>' for r in c['rows'])}
            </tbody>
          </table>
        </div>
        <p><small>{esc(c['note'])}</small></p>
      </div>
    </section>
"""
    body = f"""
    <nav class="wrap uses-crumbs" aria-label="{esc(ui['breadcrumb_aria'])}"><a href="{home}">Provaro</a> <span aria-hidden="true">/</span> <a href="{home}uses/">{esc(ui['nav_uses'])}</a> <span aria-hidden="true">/</span> <span aria-current="page">{esc(p['eyebrow'])}</span></nav>

    <section class="section uses-problem">
      <div class="wrap uses-split">
        <div class="prose-inner">
          <h2>{esc(p['problem']['h2'])}</h2>
{problem}
        </div>
        <figure class="uses-photo">
          <img src="/assets/photos/job-shower-marked.jpg" alt="{esc(ui['photo_alt'])}" width="709" height="508" loading="lazy" />
          <figcaption>{esc(ui['photo_caption'])}</figcaption>
        </figure>
      </div>
    </section>
{compare}
    <section class="section uses-how">
      <div class="wrap">
        <div class="head"><span class="eyebrow">{esc(ui['how_eyebrow'])}</span><h2>{esc(ui['how_h2'])}</h2></div>
        <ol class="uses-steps">
{steps}
        </ol>
      </div>
    </section>

    <section class="section uses-list">
      <div class="wrap narrow prose-inner">
        <h2>{esc(p['list']['h2'])}</h2>
        <p class="lede">{esc(p['list']['intro'])}</p>
        <ul class="uses-ticks">
{items}
        </ul>
      </div>
    </section>
{template}
    <section class="section uses-faq">
      <div class="wrap">
        <div class="head centered"><span class="eyebrow">{esc(ui['faq_eyebrow'])}</span><h2>{esc(ui['faq_h2'])}</h2></div>
        <div class="faq">
{faq}
        </div>
      </div>
    </section>

    <section class="section uses-related">
      <div class="wrap">
        <div class="head"><span class="eyebrow">{esc(rh['eyebrow'])}</span><h2>{esc(rh['h2'])}</h2></div>
        <div class="uses-grid">
{related}
        </div>
        <p class="uses-all"><a href="{home}uses/">{esc(ui['all_link'])} &rarr;</a></p>
      </div>
    </section>
"""
    return (head(pg, p["title"], p["description"], rel, ld, langs) + "\n"
            + header(pg, p["ct"], rel, langs)
            + hero(pg, p["eyebrow"], p["h1"], p["lede"], p["ct"], second, p["shot"])
            + body + close(pg, p["ct"]))


def hub_page(pg, langs):
    cat, ui, home = pg.cat, pg.ui, prefix(pg.lang)
    h, rel = cat["hub"], "uses/"
    ld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": h["title"],
        "url": f"{SITE}{home}{rel}",
        "inLanguage": pg.lang["tag"],
        "description": h["description"],
        "hasPart": [{"@type": "WebPage", "name": p["eyebrow"], "url": f"{SITE}{home}{p['slug']}/"}
                    for p in cat["pages"]],
    }
    groups = "\n".join(
        f"""        <h2 class="uses-group">{esc(g['name'])}</h2>
        <div class="uses-grid">
{chr(10).join(card(pg, s) for s in g['slugs'])}
        </div>""" for g in cat["groups"])
    second = f'<a class="btn btn-line" href="{home}#how">{esc(ui["hub_second"])}</a>'
    body = f"""
    <section class="section uses-hub">
      <div class="wrap">
{groups}
      </div>
    </section>
"""
    return (head(pg, h["title"], h["description"], rel, ld, langs) + "\n" + header(pg, "uses", rel, langs)
            + hero(pg, h["eyebrow"], h["h1"], h["lede"], "uses", second, h["shot"]) + body + close(pg, "uses"))


def sitemap_block(rels, langs, lastmod):
    rows = [BEGIN]
    for rel in rels:
        alts = "\n".join(
            [f'    <xhtml:link rel="alternate" hreflang="x-default" href="{SITE}/{rel}" />']
            + [f'    <xhtml:link rel="alternate" hreflang="{l["tag"]}" href="{SITE}{prefix(l)}{rel}" />' for l in langs])
        for l in langs:
            rows.append(f"""  <url>
    <loc>{SITE}{prefix(l)}{rel}</loc>
{alts}
    <lastmod>{lastmod}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>{'0.8' if rel == 'uses/' else '0.7'}</priority>
  </url>""")
    rows.append(END)
    return "\n".join(rows)


def llms_txt(en):
    """A plain summary for AI answer engines, which already send visitors here."""
    lines = [
        "# Provaro",
        "",
        "> Provaro is an iPhone and iPad app for tradespeople that turns job photos into a branded PDF",
        "> report on site, in under a minute. Photos are marked up with arrows, circles and text; the report",
        "> carries the business's logo and details. Works offline, no account, free to make and send reports;",
        "> a one-time Pro purchase adds branding and iCloud sync. No subscription. By 12F ApS, Denmark.",
        "",
        f"- [Provaro home]({SITE}/): what the app does, pricing and FAQ",
        f"- [App Store]({STORE.format(store='us')})",
        f"- [Sample report (PDF)]({SITE}/assets/provaro-sample-report.pdf)",
        "",
        "## Use cases",
        "",
    ]
    for g in en["groups"]:
        lines += [f"### {g['name']}", ""]
        for s in g["slugs"]:
            p = next(x for x in en["pages"] if x["slug"] == s)
            lines.append(f"- [{p['eyebrow']}]({SITE}/{s}/): {p['description']}")
        lines.append("")
    langs = ", ".join(f"{l['name']} ({SITE}{prefix(l)})" for l in LANGS[1:])
    lines += ["## Languages", "", f"Every page above also exists in {langs}, under the same path.", ""]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="fail if anything is stale; write nothing")
    args = ap.parse_args()

    pricing = json.loads(PRICING.read_text())
    en = json.loads((CONTENT / "en.json").read_text())
    slugs = [p["slug"] for p in en["pages"]]
    for p in en["pages"]:
        for r in p["related"]:
            assert r in slugs, f"{p['slug']}: unknown related page {r}"
    assert sorted(s for g in en["groups"] for s in g["slugs"]) == sorted(slugs), \
        "every page belongs to exactly one hub group"

    missing = [l["dirname"] for l in LANGS[1:] if not (CONTENT / f"{l['dirname']}.json").exists()]
    if missing:
        raise SystemExit(f"no catalogue for {', '.join(missing)} — every language needs content/uses/<lang>.json")

    out = {}
    for lang in LANGS:
        cat = en if not lang["dirname"] else json.loads((CONTENT / f"{lang['dirname']}.json").read_text())
        pg = Page(lang, cat, pricing)
        base = ROOT / lang["dirname"] if lang["dirname"] else ROOT
        out[base / "uses" / "index.html"] = hub_page(pg, LANGS)
        for p in cat["pages"]:
            out[base / p["slug"] / "index.html"] = use_page(pg, p, LANGS)

    out[LLMS] = llms_txt(en)

    # The block keeps its lastmod until a page actually changes, so --check
    # passes on an untouched tree and IndexNow only hears about real edits.
    sm = SITEMAP.read_text()
    if BEGIN in sm:
        before, rest = sm.split(BEGIN, 1)
        lastmod, after = rest.split("<lastmod>")[1][:10], rest.split(END, 1)[1]
    else:
        before, tail = sm.rsplit("</urlset>", 1)
        lastmod, after = None, "\n</urlset>" + tail
        before = before.rstrip("\n") + "\n"
    if lastmod is None or any(not f.exists() or f.read_text() != s for f, s in out.items()):
        lastmod = datetime.date.today().isoformat()
    out[SITEMAP] = before + sitemap_block(["uses/"] + [f"{s}/" for s in slugs], LANGS, lastmod) + after

    stale = [f for f, s in out.items() if not f.exists() or f.read_text() != s]
    if args.check:
        for f in stale:
            print(f"stale: {f.relative_to(ROOT)}", file=sys.stderr)
        sys.exit(1 if stale else 0)
    for f in stale:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(out[f])
    pages = sum(f.name == "index.html" for f in out)
    print(f"wrote {len(stale)} file(s); {pages} pages in {len(LANGS)} languages")


if __name__ == "__main__":
    main()
