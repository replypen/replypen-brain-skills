"""Every URL in the old site's sitemap must answer 200 on the new site (after at most the redirects it follows).

Usage: python3 -I old_urls.py <old sitemap URL> <new base URL>
  e.g. old_urls.py https://www.example.be/wp-sitemap.xml https://site-example.example-sites.workers.dev
Handles a sitemap index (WordPress wp-sitemap.xml, Yoast sitemap_index.xml) one level deep. Run it before the
domain switch: each "not 200" is a page Google knows that would 404 after the move (build it or add a 301).
"""
import re, sys, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

UA = {"User-Agent": "Mozilla/5.0"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def status(base, path):
    try:
        with urllib.request.urlopen(urllib.request.Request(base + path, method="HEAD", headers=UA), timeout=30) as r:
            return path, r.status
    except urllib.error.HTTPError as e:
        return path, e.code


def main(sitemap, new_base):
    locs = re.findall(r"<loc>([^<]+)</loc>", get(sitemap))
    urls = []
    for loc in locs:
        urls += re.findall(r"<loc>([^<]+)</loc>", get(loc)) if loc.endswith(".xml") else [loc]
    paths = sorted({urlsplit(u).path or "/" for u in urls})
    with ThreadPoolExecutor(12) as ex:
        res = list(ex.map(lambda p: status(new_base.rstrip("/"), p), paths))
    bad = [r for r in res if r[1] != 200]
    print(f"old urls: {len(paths)}  200: {len(paths) - len(bad)}  not 200: {len(bad)}")
    for p, code in bad:
        print(f"  {code} {p}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main(*sys.argv[1:3])
