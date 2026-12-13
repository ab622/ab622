#!/usr/bin/env python3
"""Validate all local asset paths and external image/link URLs in README.md."""

import os
import re
import ssl
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

README_PATH = "README.md"
# Domains that block automated HTTP clients (e.g., LinkedIn returns HTTP 999)
SKIP_DOMAINS = ("linkedin.com", "www.linkedin.com")
ERROR_MARKERS = ("something went wrong", "rate limit", "exceeded", "user not found")


def check_local(path: str) -> tuple[bool, str]:
    clean = path.lstrip("./")
    if os.path.isfile(clean):
        return True, f"OK [LOCAL]: {path}"
    return False, f"FAIL [MISSING LOCAL FILE]: {path}"


def check_remote(url: str) -> tuple[bool, str]:
    if any(domain in url for domain in SKIP_DOMAINS):
        return True, f"SKIP [BOT-PROTECTED]: {url}"

    ctx = ssl.create_default_context()
    method = "HEAD" if url.startswith("https://github.com/") else "GET"
    req = urllib.request.Request(
        url,
        method=method,
        headers={"User-Agent": "Mozilla/5.0 (compatible; ReadmeHealthCheck/1.0)"},
    )
    last_err = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=15) as res:
                if res.status >= 400:
                    return False, f"FAIL [HTTP {res.status}]: {url}"
                if method == "GET" and "image/svg" in res.headers.get("Content-Type", "") and "shields.io" not in url:
                    body = res.read(4096).decode("utf-8", errors="ignore").lower()
                    for marker in ERROR_MARKERS:
                        if marker in body:
                            return False, f"FAIL [ERROR SVG '{marker}']: {url}"
                return True, f"OK [{res.status}]: {url}"
        except urllib.error.HTTPError as e:
            return False, f"FAIL [HTTP {e.code}]: {url}"
        except Exception as e:
            last_err = e
    return False, f"FAIL [ERR]: {url} -> {last_err}"


def main() -> int:
    with open(README_PATH, "r", encoding="utf-8") as f:
        content = f.read()

    asset_refs = sorted(set(re.findall(r'(?:src|srcset)="([^"]+)"', content)))
    href_refs = sorted(set(re.findall(r'href="(https?://[^"]+)"', content)))
    md_links = sorted(set(re.findall(r'\]\((https?://[^)]+)\)', content)))

    local_paths = [p for p in asset_refs if not p.startswith("http")]
    remote_urls = sorted(set([u for u in asset_refs if u.startswith("http")] + href_refs + md_links))

    print(f"Checking {len(local_paths)} local assets and {len(remote_urls)} remote URLs...")

    failures = []
    for p in local_paths:
        ok, msg = check_local(p)
        print(msg)
        if not ok:
            failures.append(msg)

    with ThreadPoolExecutor(max_workers=6) as pool:
        for ok, msg in pool.map(check_remote, remote_urls):
            print(msg)
            if not ok:
                failures.append(msg)

    if failures:
        print(f"\nFound {len(failures)} broken reference(s):")
        for fail in failures:
            print(f"  - {fail}")
        return 1

    print("\nAll README assets and URLs are healthy.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
