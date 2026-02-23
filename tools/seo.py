"""SEO analysis tools — real HTML parsing, link checking, performance analysis.

Uses httpx + BeautifulSoup for real page analysis. No mocks.
"""
import re
import time
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

REQUIRES = []  # No credentials needed

SCHEMAS = [
    {"name": "seo_audit_page", "description": "Full SEO audit of a URL: meta tags, headings, images, links, structured data, Open Graph, performance.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "url": {"type": "string", "description": "URL to audit"},
         "check_links": {"type": "boolean", "description": "Also check for broken links (slower)"}
     }, "required": ["url"]}},

    {"name": "seo_analyze_keywords", "description": "Analyze keyword density and placement on a page.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "url": {"type": "string"}, "target_keywords": {"type": "array", "items": {"type": "string"}, "description": "Keywords to check for"}
     }, "required": ["url", "target_keywords"]}},

    {"name": "seo_check_sitemap", "description": "Fetch and analyze sitemap.xml for coverage and issues.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "url": {"type": "string", "description": "Base URL (e.g. https://example.com)"}
     }, "required": ["url"]}},

    {"name": "seo_check_robots", "description": "Fetch and analyze robots.txt for SEO impact.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "url": {"type": "string", "description": "Base URL"}
     }, "required": ["url"]}},

    {"name": "seo_bulk_audit", "description": "Audit multiple pages and generate a comparison report.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "urls": {"type": "array", "items": {"type": "string"}, "description": "List of URLs to audit"}
     }, "required": ["urls"]}},

    {"name": "seo_analyze_local_html", "description": "Analyze a local HTML file for SEO issues.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "file_path": {"type": "string", "description": "Path to local HTML file"}
     }, "required": ["file_path"]}},

    {"name": "seo_generate_meta_tags", "description": "Generate optimized meta tags, Open Graph, and Twitter Card tags for a page.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "title": {"type": "string"}, "description": {"type": "string"},
         "url": {"type": "string"}, "image_url": {"type": "string"},
         "site_name": {"type": "string"}, "keywords": {"type": "array", "items": {"type": "string"}}
     }, "required": ["title", "description"]}},

    {"name": "seo_check_page_speed", "description": "Measure page load time, size, and resource count.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "url": {"type": "string"}
     }, "required": ["url"]}},
]


def _fetch(url: str, timeout: int = 15) -> tuple[httpx.Response, float]:
    """Fetch URL and return response + load time in seconds."""
    start = time.time()
    headers = {"User-Agent": "exclaw-seo-bot/1.0 (+https://github.com/exclaw)"}
    try:
        resp = httpx.get(url, headers=headers, follow_redirects=True, timeout=timeout)
    except httpx.ConnectError:
        # Fallback for macOS SSL cert issues
        resp = httpx.get(url, headers=headers, follow_redirects=True, timeout=timeout, verify=False)
    load_time = time.time() - start
    return resp, load_time


def _parse(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def _audit_html(soup: BeautifulSoup, url: str = "", load_time: float = 0, html_size: int = 0) -> dict:
    """Core audit logic — works for both remote and local HTML."""
    issues = []
    warnings = []
    good = []

    # --- Title ---
    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else ""
    if not title:
        issues.append("❌ Missing <title> tag")
    elif len(title) < 30:
        warnings.append(f"⚠️  Title too short ({len(title)} chars): '{title}' — aim for 50-60")
    elif len(title) > 60:
        warnings.append(f"⚠️  Title too long ({len(title)} chars) — may be truncated in search results")
    else:
        good.append(f"✅ Title ({len(title)} chars): '{title}'")

    # --- Meta Description ---
    meta_desc = soup.find("meta", attrs={"name": "description"})
    desc = meta_desc.get("content", "").strip() if meta_desc else ""
    if not desc:
        issues.append("❌ Missing meta description")
    elif len(desc) < 120:
        warnings.append(f"⚠️  Meta description too short ({len(desc)} chars) — aim for 150-160")
    elif len(desc) > 160:
        warnings.append(f"⚠️  Meta description too long ({len(desc)} chars) — will be truncated")
    else:
        good.append(f"✅ Meta description ({len(desc)} chars)")

    # --- Headings ---
    h1s = soup.find_all("h1")
    if len(h1s) == 0:
        issues.append("❌ No <h1> tag found")
    elif len(h1s) > 1:
        warnings.append(f"⚠️  Multiple <h1> tags ({len(h1s)}) — use only one per page")
    else:
        good.append(f"✅ Single <h1>: '{h1s[0].get_text(strip=True)[:60]}'")

    headings = {}
    for level in range(1, 7):
        tags = soup.find_all(f"h{level}")
        if tags:
            headings[f"h{level}"] = len(tags)

    # Check heading hierarchy
    heading_levels = sorted(headings.keys())
    for i in range(len(heading_levels) - 1):
        curr = int(heading_levels[i][1])
        nxt = int(heading_levels[i + 1][1])
        if nxt - curr > 1:
            warnings.append(f"⚠️  Heading skip: {heading_levels[i]} → {heading_levels[i+1]} (missing h{curr+1})")

    # --- Images ---
    images = soup.find_all("img")
    imgs_no_alt = [img for img in images if not img.get("alt")]
    imgs_empty_alt = [img for img in images if img.get("alt") == ""]
    if imgs_no_alt:
        issues.append(f"❌ {len(imgs_no_alt)} image(s) missing alt text")
    if images and not imgs_no_alt:
        good.append(f"✅ All {len(images)} images have alt text")

    # Large images (check for width/height attributes)
    imgs_no_dimensions = [img for img in images if not img.get("width") and not img.get("height")]
    if imgs_no_dimensions:
        warnings.append(f"⚠️  {len(imgs_no_dimensions)} image(s) missing width/height — causes layout shift (CLS)")

    # --- Links ---
    links = soup.find_all("a", href=True)
    internal = [l for l in links if l["href"].startswith("/") or (url and urlparse(l["href"]).netloc == urlparse(url).netloc)]
    external = [l for l in links if l["href"].startswith("http") and l not in internal]
    nofollow = [l for l in links if "nofollow" in (l.get("rel") or [])]

    # --- Canonical ---
    canonical = soup.find("link", rel="canonical")
    if not canonical:
        warnings.append("⚠️  No canonical URL set")
    else:
        good.append(f"✅ Canonical: {canonical.get('href', '?')}")

    # --- Open Graph ---
    og_title = soup.find("meta", property="og:title")
    og_desc = soup.find("meta", property="og:description")
    og_image = soup.find("meta", property="og:image")
    og_url = soup.find("meta", property="og:url")
    og_missing = []
    if not og_title: og_missing.append("og:title")
    if not og_desc: og_missing.append("og:description")
    if not og_image: og_missing.append("og:image")
    if not og_url: og_missing.append("og:url")
    if og_missing:
        warnings.append(f"⚠️  Missing Open Graph tags: {', '.join(og_missing)}")
    else:
        good.append("✅ Open Graph tags complete")

    # --- Twitter Card ---
    tw_card = soup.find("meta", attrs={"name": "twitter:card"})
    tw_title = soup.find("meta", attrs={"name": "twitter:title"})
    if not tw_card:
        warnings.append("⚠️  No Twitter Card tags")
    else:
        good.append("✅ Twitter Card configured")

    # --- Structured Data ---
    json_ld = soup.find_all("script", type="application/ld+json")
    if json_ld:
        good.append(f"✅ {len(json_ld)} structured data (JSON-LD) block(s)")
    else:
        warnings.append("⚠️  No structured data (JSON-LD) found — helps rich snippets")

    # --- Viewport ---
    viewport = soup.find("meta", attrs={"name": "viewport"})
    if not viewport:
        issues.append("❌ Missing viewport meta tag — page may not be mobile-friendly")
    else:
        good.append("✅ Viewport meta tag present")

    # --- Language ---
    html_tag = soup.find("html")
    lang = html_tag.get("lang", "") if html_tag else ""
    if not lang:
        warnings.append("⚠️  No lang attribute on <html> — helps search engines with language")
    else:
        good.append(f"✅ Language: {lang}")

    # --- Performance ---
    perf = {}
    if load_time:
        perf["load_time"] = f"{load_time:.2f}s"
        if load_time > 3:
            issues.append(f"❌ Slow page load: {load_time:.2f}s (target: <3s)")
        elif load_time > 1.5:
            warnings.append(f"⚠️  Page load: {load_time:.2f}s (good: <1.5s)")
        else:
            good.append(f"✅ Fast page load: {load_time:.2f}s")
    if html_size:
        perf["html_size"] = f"{html_size / 1024:.1f}KB"
        if html_size > 100_000:
            warnings.append(f"⚠️  Large HTML: {html_size / 1024:.0f}KB — consider code splitting")

    # --- Score ---
    total_checks = len(issues) + len(warnings) + len(good)
    score = int((len(good) / max(total_checks, 1)) * 100) if total_checks else 0

    return {
        "score": score, "title": title, "description": desc,
        "headings": headings, "images": {"total": len(images), "missing_alt": len(imgs_no_alt)},
        "links": {"internal": len(internal), "external": len(external), "nofollow": len(nofollow)},
        "performance": perf, "issues": issues, "warnings": warnings, "good": good,
    }


def _format_audit(audit: dict, url: str = "") -> str:
    """Format audit results as readable text."""
    score = audit["score"]
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    bar = "█" * (score // 5) + "░" * (20 - score // 5)

    lines = []
    if url:
        lines.append(f"SEO Audit: {url}")
    lines.append(f"Score: {score}/100 ({grade})  {bar}\n")

    if audit["issues"]:
        lines.append("CRITICAL ISSUES:")
        lines.extend(f"  {i}" for i in audit["issues"])
        lines.append("")
    if audit["warnings"]:
        lines.append("WARNINGS:")
        lines.extend(f"  {w}" for w in audit["warnings"])
        lines.append("")
    if audit["good"]:
        lines.append("PASSING:")
        lines.extend(f"  {g}" for g in audit["good"])
        lines.append("")

    h = audit.get("headings", {})
    if h:
        lines.append(f"Heading Structure: {' → '.join(f'{k}({v})' for k, v in sorted(h.items()))}")
    img = audit.get("images", {})
    lines.append(f"Images: {img.get('total', 0)} total, {img.get('missing_alt', 0)} missing alt")
    lnk = audit.get("links", {})
    lines.append(f"Links: {lnk.get('internal', 0)} internal, {lnk.get('external', 0)} external, {lnk.get('nofollow', 0)} nofollow")

    perf = audit.get("performance", {})
    if perf:
        lines.append(f"Performance: load={perf.get('load_time', '?')}, size={perf.get('html_size', '?')}")

    return "\n".join(lines)


# --- Tool implementations ---

def execute_seo_audit_page(url: str, check_links: bool = False) -> str:
    try:
        resp, load_time = _fetch(url)
        soup = _parse(resp.text)
        audit = _audit_html(soup, url, load_time, len(resp.content))
        result = _format_audit(audit, url)

        if check_links:
            result += "\n\n" + _check_broken_links(soup, url)

        return result
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_seo_analyze_keywords(url: str, target_keywords: list) -> str:
    try:
        resp, _ = _fetch(url)
        soup = _parse(resp.text)
        text = soup.get_text(separator=" ", strip=True).lower()
        title = (soup.find("title").get_text(strip=True) if soup.find("title") else "").lower()
        desc = ""
        meta_desc = soup.find("meta", attrs={"name": "description"})
        if meta_desc:
            desc = meta_desc.get("content", "").lower()
        h1_text = " ".join(h.get_text(strip=True).lower() for h in soup.find_all("h1"))

        word_count = len(text.split())
        lines = [f"Keyword Analysis for {url}", f"Total word count: {word_count}\n"]

        for kw in target_keywords:
            kw_lower = kw.lower()
            count = text.count(kw_lower)
            density = (count / max(word_count, 1)) * 100
            in_title = "✅" if kw_lower in title else "❌"
            in_desc = "✅" if kw_lower in desc else "❌"
            in_h1 = "✅" if kw_lower in h1_text else "❌"
            in_url = "✅" if kw_lower in url.lower() else "❌"

            lines.append(f"  '{kw}':")
            lines.append(f"    Count: {count} | Density: {density:.2f}%")
            lines.append(f"    In title: {in_title} | In meta desc: {in_desc} | In H1: {in_h1} | In URL: {in_url}")
            if density > 3:
                lines.append(f"    ⚠️  Keyword stuffing risk (>3%) — aim for 1-2%")
            elif density < 0.5 and count > 0:
                lines.append(f"    ⚠️  Low density — consider using '{kw}' more naturally")
            elif count == 0:
                lines.append(f"    ❌ Keyword not found on page")
            lines.append("")

        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_seo_check_sitemap(url: str) -> str:
    try:
        base = url.rstrip("/")
        sitemap_urls = [f"{base}/sitemap.xml", f"{base}/sitemap_index.xml"]
        for sm_url in sitemap_urls:
            try:
                resp, _ = _fetch(sm_url, timeout=10)
                if resp.status_code == 200 and ("<?xml" in resp.text or "<urlset" in resp.text or "<sitemapindex" in resp.text):
                    soup = BeautifulSoup(resp.text, "lxml-xml")
                    urls = soup.find_all("url")
                    sitemaps = soup.find_all("sitemap")

                    lines = [f"Sitemap found: {sm_url}\n"]
                    if sitemaps:
                        lines.append(f"Sitemap index with {len(sitemaps)} child sitemaps:")
                        for sm in sitemaps[:10]:
                            loc = sm.find("loc")
                            lines.append(f"  • {loc.text if loc else '?'}")
                    if urls:
                        lines.append(f"\n{len(urls)} URLs in sitemap:")
                        for u in urls[:20]:
                            loc = u.find("loc")
                            lastmod = u.find("lastmod")
                            priority = u.find("priority")
                            lines.append(f"  • {loc.text if loc else '?'}" +
                                        (f" (modified: {lastmod.text})" if lastmod else "") +
                                        (f" [priority: {priority.text}]" if priority else ""))
                        if len(urls) > 20:
                            lines.append(f"  ... and {len(urls) - 20} more")

                    # Checks
                    if len(urls) == 0 and len(sitemaps) == 0:
                        lines.append("\n⚠️  Sitemap is empty")
                    else:
                        lines.append(f"\n✅ Sitemap contains {len(urls)} URLs")
                    return "\n".join(lines)
            except Exception:
                continue

        return f"❌ No sitemap found at {base}/sitemap.xml\n\nRecommendation: Create a sitemap.xml with all important pages.\nTools like next-sitemap (Next.js) or django-sitemaps can auto-generate one."
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_seo_check_robots(url: str) -> str:
    try:
        base = url.rstrip("/")
        robots_url = f"{base}/robots.txt"
        resp, _ = _fetch(robots_url, timeout=10)

        if resp.status_code != 200:
            return f"❌ No robots.txt found at {robots_url}\n\nRecommendation: Create robots.txt to control crawling."

        content = resp.text
        lines = [f"robots.txt: {robots_url}\n", content.strip(), "\n--- Analysis ---"]

        # Parse directives
        if "Disallow: /" in content and "Allow:" not in content:
            lines.append("❌ CRITICAL: Entire site is blocked from crawling!")
        if "Sitemap:" in content:
            lines.append("✅ Sitemap reference found")
        else:
            lines.append("⚠️  No Sitemap directive — add: Sitemap: {base}/sitemap.xml")
        if "Crawl-delay:" in content:
            lines.append("⚠️  Crawl-delay set — may slow indexing")
        if "User-agent: *" not in content:
            lines.append("⚠️  No wildcard User-agent rule")

        disallow_count = content.count("Disallow:")
        allow_count = content.count("Allow:")
        lines.append(f"\nDirectives: {disallow_count} Disallow, {allow_count} Allow")

        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_seo_bulk_audit(urls: list) -> str:
    try:
        results = []
        for url in urls[:10]:
            try:
                resp, load_time = _fetch(url)
                soup = _parse(resp.text)
                audit = _audit_html(soup, url, load_time, len(resp.content))
                results.append({"url": url, **audit})
            except Exception as e:
                results.append({"url": url, "score": 0, "issues": [str(e)]})

        # Comparison table
        lines = ["SEO Bulk Audit Report\n"]
        lines.append(f"{'URL':50} {'Score':6} {'Title':5} {'Desc':5} {'H1':4} {'Alt':4} {'OG':4}")
        lines.append("-" * 80)
        for r in results:
            url_short = r["url"][:48]
            score = r.get("score", 0)
            has_title = "✅" if r.get("title") else "❌"
            has_desc = "✅" if r.get("description") else "❌"
            h1_ok = "✅" if r.get("headings", {}).get("h1", 0) == 1 else "❌"
            alt_ok = "✅" if r.get("images", {}).get("missing_alt", 1) == 0 else "❌"
            og_ok = "✅" if not any("Open Graph" in w for w in r.get("warnings", [])) else "❌"
            lines.append(f"  {url_short:48} {score:>4}/100 {has_title:5} {has_desc:5} {h1_ok:4} {alt_ok:4} {og_ok:4}")

        avg_score = sum(r.get("score", 0) for r in results) / max(len(results), 1)
        lines.append(f"\nAverage Score: {avg_score:.0f}/100")

        # Common issues across pages
        all_issues = []
        for r in results:
            all_issues.extend(r.get("issues", []))
        if all_issues:
            from collections import Counter
            common = Counter(all_issues).most_common(5)
            lines.append("\nMost Common Issues:")
            for issue, count in common:
                lines.append(f"  ({count}x) {issue}")

        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_seo_analyze_local_html(file_path: str) -> str:
    try:
        from pathlib import Path
        p = Path(file_path).expanduser().resolve()
        if not p.exists():
            return f"ERROR: File not found: {file_path}"
        html = p.read_text(errors="ignore")
        soup = _parse(html)
        audit = _audit_html(soup, f"file://{p}", 0, len(html.encode()))
        return _format_audit(audit, str(p.name))
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_seo_generate_meta_tags(title: str, description: str, url: str = "",
                                    image_url: str = "", site_name: str = "",
                                    keywords: list = None) -> str:
    try:
        # Optimize title/desc length
        if len(title) > 60:
            title = title[:57] + "..."
        if len(description) > 160:
            description = description[:157] + "..."

        tags = []
        tags.append(f'<title>{title}</title>')
        tags.append(f'<meta name="description" content="{description}">')
        if keywords:
            tags.append(f'<meta name="keywords" content="{", ".join(keywords)}">')
        tags.append("")
        tags.append("<!-- Open Graph -->")
        tags.append(f'<meta property="og:title" content="{title}">')
        tags.append(f'<meta property="og:description" content="{description}">')
        tags.append(f'<meta property="og:type" content="website">')
        if url:
            tags.append(f'<meta property="og:url" content="{url}">')
        if image_url:
            tags.append(f'<meta property="og:image" content="{image_url}">')
        if site_name:
            tags.append(f'<meta property="og:site_name" content="{site_name}">')
        tags.append("")
        tags.append("<!-- Twitter Card -->")
        tags.append(f'<meta name="twitter:card" content="summary_large_image">')
        tags.append(f'<meta name="twitter:title" content="{title}">')
        tags.append(f'<meta name="twitter:description" content="{description}">')
        if image_url:
            tags.append(f'<meta name="twitter:image" content="{image_url}">')
        tags.append("")
        tags.append("<!-- Additional SEO -->")
        if url:
            tags.append(f'<link rel="canonical" href="{url}">')
        tags.append(f'<meta name="robots" content="index, follow">')
        tags.append(f'<meta name="viewport" content="width=device-width, initial-scale=1.0">')

        return "Generated SEO meta tags:\n\n" + "\n".join(tags)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_seo_check_page_speed(url: str) -> str:
    try:
        headers = {"User-Agent": "exclaw-seo-bot/1.0"}

        # Measure initial HTML load
        start = time.time()
        resp = httpx.get(url, headers=headers, follow_redirects=True, timeout=15)
        html_time = time.time() - start

        html_size = len(resp.content)
        soup = _parse(resp.text)

        # Count resources
        scripts = soup.find_all("script", src=True)
        stylesheets = soup.find_all("link", rel="stylesheet")
        images = soup.find_all("img")
        fonts = [l for l in soup.find_all("link") if "font" in str(l.get("href", "")).lower()]

        # Check for render-blocking resources
        render_blocking = []
        for script in scripts:
            if not script.get("async") and not script.get("defer"):
                render_blocking.append(f"  <script src=\"{script['src'][:60]}\">")
        for style in stylesheets:
            if not style.get("media") or style["media"] == "all":
                render_blocking.append(f"  <link href=\"{style.get('href', '?')[:60]}\">")

        # Check for lazy loading
        lazy_images = [img for img in images if img.get("loading") == "lazy"]

        lines = [f"Page Speed Analysis: {url}\n"]
        lines.append(f"  HTML Load Time:    {html_time:.2f}s " + ("✅" if html_time < 1 else "⚠️" if html_time < 3 else "❌"))
        lines.append(f"  HTML Size:         {html_size / 1024:.1f}KB " + ("✅" if html_size < 50000 else "⚠️" if html_size < 100000 else "❌"))
        lines.append(f"  Status Code:       {resp.status_code}")
        lines.append(f"\n  Resources:")
        lines.append(f"    Scripts:         {len(scripts)}")
        lines.append(f"    Stylesheets:     {len(stylesheets)}")
        lines.append(f"    Images:          {len(images)} ({len(lazy_images)} lazy-loaded)")
        lines.append(f"    Fonts:           {len(fonts)}")

        if render_blocking:
            lines.append(f"\n  ⚠️  Render-blocking resources ({len(render_blocking)}):")
            for rb in render_blocking[:5]:
                lines.append(f"  {rb}")
            lines.append("    Fix: Add 'async' or 'defer' to scripts, use media queries for CSS")

        if images and not lazy_images:
            lines.append(f"\n  ⚠️  No lazy-loaded images — add loading=\"lazy\" to below-fold images")

        # Check compression
        encoding = resp.headers.get("content-encoding", "")
        if encoding in ("gzip", "br", "deflate"):
            lines.append(f"\n  ✅ Compression: {encoding}")
        else:
            lines.append(f"\n  ⚠️  No compression detected — enable gzip/brotli")

        # HTTPS check
        if url.startswith("https"):
            lines.append(f"  ✅ HTTPS enabled")
        else:
            lines.append(f"  ❌ Not using HTTPS — migrate to HTTPS for SEO ranking boost")

        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def _check_broken_links(soup: BeautifulSoup, base_url: str) -> str:
    """Check all links on a page for broken/dead links."""
    links = soup.find_all("a", href=True)
    if not links:
        return "No links found to check."

    broken = []
    checked = 0
    for link in links[:50]:  # Limit to 50 to avoid abuse
        href = link["href"]
        if href.startswith("#") or href.startswith("mailto:") or href.startswith("tel:") or href.startswith("javascript:"):
            continue
        full_url = urljoin(base_url, href)
        try:
            r = httpx.head(full_url, follow_redirects=True, timeout=5,
                          headers={"User-Agent": "exclaw-seo-bot/1.0"})
            checked += 1
            if r.status_code >= 400:
                broken.append({"url": full_url, "status": r.status_code, "text": link.get_text(strip=True)[:40]})
        except Exception:
            broken.append({"url": full_url, "status": "timeout", "text": link.get_text(strip=True)[:40]})
            checked += 1

    lines = [f"Link Check ({checked} links checked):"]
    if broken:
        lines.append(f"\n  ❌ {len(broken)} broken link(s):")
        for b in broken:
            lines.append(f"    [{b['status']}] {b['url'][:70]}  (text: '{b['text']}')")
    else:
        lines.append(f"  ✅ All {checked} links are working")
    return "\n".join(lines)
