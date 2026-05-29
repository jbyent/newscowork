#!/usr/bin/env python3
"""
scrape_selected.py — 선별된 기사 URL만 본문 스크랩

선별 단계에서 만든 preselect.json의 URL 목록을 받아
각 기사 본문을 스크랩하고 bodies.json으로 출력.

사용법:
  .venv\Scripts\python scrape_selected.py \
    --in reports\{run_id}.preselect.json \
    --out reports\{run_id}.bodies.json
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import time

import requests
from bs4 import BeautifulSoup

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36"
)
TIMEOUT = 15
INTER_REQUEST_DELAY = 0.4

ARTICLE_SELECTORS = [
    "article",
    "[itemprop='articleBody']",
    ".article_body",
    "#article-body",
    ".article-content",
    "#articleBodyContents",
    "#articeBody",
    "#newsct_article",
    ".news_text",
    "#dic_area",
    ".article_view",
]


def scrape_body(url: str) -> tuple:
    try:
        r = requests.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT,
            allow_redirects=True,
        )
        if r.status_code in (403, 429):
            return None, "blocked"
        if not r.ok:
            return None, "scrape_failed"
        soup = BeautifulSoup(r.text, "html.parser")
        body = None
        for sel in ARTICLE_SELECTORS:
            el = soup.select_one(sel)
            if el:
                txt = el.get_text(separator=" ", strip=True)
                if len(txt) >= 200:
                    body = txt
                    break
        if not body:
            og = soup.find("meta", property="og:description")
            if og and og.get("content"):
                body = og["content"].strip()
        if not body:
            return None, "scrape_failed"
        body = re.sub(r"\s+", " ", body).strip()
        return body[:10000], "ok"
    except requests.exceptions.Timeout:
        return None, "scrape_failed"
    except Exception as e:
        print(f"[scrape error] {url}: {e}", file=sys.stderr)
        return None, "scrape_failed"


def main() -> None:
    p = argparse.ArgumentParser(description="선별 기사 본문 스크랩")
    p.add_argument("--in", dest="input", required=True,
                   help="preselect.json 경로 (포맷: {\"urls\": [...]})")
    p.add_argument("--out", required=True,
                   help="출력 bodies.json 경로")
    args = p.parse_args()

    with open(args.input, encoding="utf-8") as f:
        data = json.load(f)

    urls = data.get("urls", [])
    total = len(urls)
    print(f"스크랩 대상: {total}건", file=sys.stderr)

    results = {}
    ok, failed, blocked = 0, 0, 0

    for i, url in enumerate(urls, 1):
        print(f"  [{i}/{total}] {url}", file=sys.stderr)
        body, status = scrape_body(url)
        results[url] = {
            "body": body,
            "body_length": len(body) if body else 0,
            "fetch_status": status,
        }
        if status == "ok":
            ok += 1
        elif status == "blocked":
            blocked += 1
        else:
            failed += 1
        time.sleep(INTER_REQUEST_DELAY)

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"완료: ok={ok}, failed={failed}, blocked={blocked}", file=sys.stderr)
    print(f"출력: {args.out}")


if __name__ == "__main__":
    main()
