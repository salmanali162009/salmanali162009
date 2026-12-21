#!/usr/bin/env python3
"""
Validate README.md local assets, SVG XML integrity, disallowed JS/CSS patterns,
and optionally verify external links and analytics image endpoints.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"

VOLATILE_PROXY_HOSTS = (
    "github-readme-stats.vercel.app",
    "streak-stats.demolab.com",
    "github-profile-summary-cards.vercel.app",
    "github-trophies.vercel.app",
    "readme-typing-svg.demolab.com",
    "komarev.com",
    "skillicons.dev",
    "img.shields.io",
)


def validate_svgs() -> list[str]:
    errors: list[str] = []
    svg_files = sorted(ROOT.glob("assets/**/*.svg"))
    if not svg_files:
        errors.append("No SVG files found under assets/.")
        return errors

    for svg in svg_files:
        rel = svg.relative_to(ROOT)
        try:
            content = svg.read_text(encoding="utf-8")
            ET.fromstring(content)
        except ET.ParseError as exc:
            errors.append(f"Invalid SVG XML in {rel}: {exc}")
            continue

        if re.search(r"<\s*script\b", content, re.I):
            errors.append(f"Disallowed <script> tag in {rel}")

    return errors


def validate_readme_structure() -> tuple[list[str], set[str]]:
    errors: list[str] = []
    if not README.exists():
        return ["README.md does not exist."], set()

    text = README.read_text(encoding="utf-8")

    # Disallow <script> or <iframe> in GitHub README
    if re.search(r"<\s*(script|iframe)\b", text, re.I):
        errors.append("README.md contains disallowed <script> or <iframe> tags.")

    # Collect local asset references (markdown images & HTML src/srcset/href)
    local_refs: set[str] = set()
    external_urls: set[str] = set()

    for m in re.finditer(r'!\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)', text):
        target = m.group(1).strip()
        if target.startswith(("http://", "https://")):
            external_urls.add(target)
        elif not target.startswith("#"):
            local_refs.add(target)

    for m in re.finditer(r'\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)', text):
        target = m.group(1).strip()
        if target.startswith(("http://", "https://")):
            external_urls.add(target)

    for m in re.finditer(r'(?:src|srcset|href)\s*=\s*"([^"]+)"', text, re.I):
        target = m.group(1).strip()
        if target.startswith(("http://", "https://")):
            external_urls.add(target)
        elif target.startswith(("./", "assets/", "/assets/")):
            local_refs.add(target.lstrip("/"))

    for ref in sorted(local_refs):
        clean_ref = ref.split("?")[0].split("#")[0]
        resolved = (ROOT / clean_ref).resolve()
        if not resolved.exists():
            errors.append(f"Missing local asset referenced in README.md: {ref}")
        elif resolved.stat().st_size == 0:
            errors.append(f"Empty local asset referenced in README.md: {ref}")

    return errors, external_urls


def _check_single_url(url: str) -> tuple[str | None, str | None]:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; ProfileValidator/1.0)"}
    is_proxy = any(host in url for host in VOLATILE_PROXY_HOSTS)
    last_exc: Exception | None = None

    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                status = resp.status
                if status >= 400:
                    msg = f"HTTP {status} for {url}"
                    if is_proxy and status in (429, 500, 502, 503, 504):
                        return f"[WARN] Transient proxy response: {msg}", None
                    return None, msg
                if "skillicons.dev" in url:
                    body = resp.read()
                    if len(body) <= 300:
                        return None, f"Empty skillicons SVG ({len(body)} bytes) for {url}"
                return None, None
        except urllib.error.HTTPError as exc:
            msg = f"HTTP {exc.code} for {url}"
            if exc.code == 402:
                return None, f"Payment-gated/broken external service: {msg}"
            if "linkedin.com" in url and exc.code in (403, 999):
                return f"[WARN] LinkedIn bot-protection status {exc.code} for {url}", None
            if exc.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(1.0 * (attempt + 1))
                last_exc = exc
                continue
            if is_proxy and exc.code in (429, 500, 502, 503, 504):
                return f"[WARN] Transient proxy response: {msg}", None
            return None, msg
        except Exception as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(1.0 * (attempt + 1))
                continue

    msg = f"Request failed for {url}: {last_exc}"
    if is_proxy:
        return f"[WARN] Transient proxy error: {msg}", None
    return None, msg


def check_external_urls(urls: set[str]) -> list[str]:
    errors: list[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for warn, err in pool.map(_check_single_url, sorted(urls)):
            if warn:
                print(warn)
            if err:
                errors.append(err)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-external", action="store_true", help="Verify external URLs")
    args = parser.parse_args()

    errors: list[str] = []
    errors.extend(validate_svgs())
    struct_errors, ext_urls = validate_readme_structure()
    errors.extend(struct_errors)

    if args.check_external and ext_urls:
        errors.extend(check_external_urls(ext_urls))

    if errors:
        print("VALIDATION FAILED:", file=sys.stderr)
        for err in errors:
            print(f" - {err}", file=sys.stderr)
        return 1

    print(f"Validation passed ({len(list(ROOT.glob('assets/**/*.svg')))} SVGs, {len(ext_urls)} external URLs checked={args.check_external}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
