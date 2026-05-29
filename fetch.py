#!/usr/bin/env python3
"""
fetch.py — 매일 뉴스 수집 스크립트

Google News RSS + Naver Open API에서 키워드로 뉴스를 검색하고,
인코딩된 Google URL을 디코딩한 뒤 본문을 스크랩하여
JSON으로 stdout에 출력. 추천·필터링은 Claude가 별도로 수행.

사용법:
  python3 fetch.py --keywords "전기차 배터리,AI 반도체" --hours 24

환경변수 (또는 .env):
  NAVER_CLIENT_ID
  NAVER_CLIENT_SECRET
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import time

if sys.platform == "win32":
    if sys.stdout is not None and hasattr(sys.stdout, 'buffer') and sys.stdout.buffer is not None:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    if sys.stderr is not None and hasattr(sys.stderr, 'buffer') and sys.stderr.buffer is not None:
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Optional
from urllib.parse import quote, urlparse

import feedparser
import requests
from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36"
)
KST = timezone(timedelta(hours=9))
EXCLUDE_DOMAINS = {
    "blog.naver.com",
    "m.blog.naver.com",
    "post.naver.com",
    "cafe.naver.com",
    "tistory.com",
    "brunch.co.kr",
}
NAVER_API = "https://openapi.naver.com/v1/search/news.json"
TIMEOUT = 15
INTER_REQUEST_DELAY = 0.4

# Google News RSS 언어/지역 파라미터 (hl, gl, ceid)
# 추가하려면 https://news.google.com 에서 해당 언어 검색 시 URL 파라미터 확인
GOOGLE_LANG_CONFIG = {
    "ko": ("ko", "KR", "KR:ko"),         # 한국어
    "en": ("en-US", "US", "US:en"),      # 영어 (미국)
    "en-gb": ("en-GB", "GB", "GB:en"),   # 영어 (영국)
    "fr": ("fr", "FR", "FR:fr"),         # 프랑스어
    "de": ("de", "DE", "DE:de"),         # 독일어
    "ja": ("ja", "JP", "JP:ja"),         # 일본어
    "zh": ("zh-CN", "CN", "CN:zh-CN"),   # 중국어 (간체)
    "zh-tw": ("zh-TW", "TW", "TW:zh-TW"), # 중국어 (번체, 대만)
    "es": ("es", "ES", "ES:es"),         # 스페인어 (스페인)
    "es-mx": ("es-419", "MX", "MX:es-419"), # 스페인어 (라틴아메리카)
}


def google_news_rss_url(keyword: str, lang: str) -> str:
    if lang not in GOOGLE_LANG_CONFIG:
        raise ValueError(f"unsupported lang: {lang}. supported: {list(GOOGLE_LANG_CONFIG.keys())}")
    hl, gl, ceid = GOOGLE_LANG_CONFIG[lang]
    return f"https://news.google.com/rss/search?q={quote(keyword)}&hl={hl}&gl={gl}&ceid={ceid}"


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


@dataclass
class Article:
    source: str
    keyword: str
    title: str
    url: Optional[str]
    domain: Optional[str]
    published_at: Optional[str]
    summary_or_description: Optional[str]
    body: Optional[str] = None
    body_length: int = 0
    fetch_status: str = "ok"


def fetch_google_rss(keyword: str, lang: str = "ko") -> list:
    url = google_news_rss_url(keyword, lang)
    try:
        r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
        r.raise_for_status()
        feed = feedparser.parse(r.content)
        return list(feed.entries)
    except Exception as e:
        log(f"[google rss error] {keyword} ({lang}): {e}")
        return []


def extract_base64(google_url: str) -> Optional[str]:
    try:
        parsed = urlparse(google_url)
        if parsed.netloc != "news.google.com":
            return None
        parts = parsed.path.split("/")
        if len(parts) >= 2 and parts[-2] in ("articles", "read", "rss"):
            return parts[-1]
        return None
    except Exception:
        return None


def get_decoding_params(base64_str: str) -> Optional[dict]:
    for path in (
        f"https://news.google.com/articles/{base64_str}",
        f"https://news.google.com/rss/articles/{base64_str}",
    ):
        try:
            r = requests.get(
                path,
                headers={"User-Agent": USER_AGENT},
                timeout=TIMEOUT,
                allow_redirects=True,
            )
            if not r.ok:
                continue
            soup = BeautifulSoup(r.text, "html.parser")
            el = soup.select_one("c-wiz > div[jscontroller]")
            if el:
                sig = el.get("data-n-a-sg")
                ts = el.get("data-n-a-ts")
                if sig and ts:
                    return {"signature": sig, "timestamp": ts}
        except Exception:
            continue
    return None


def decode_via_batchexecute(
    base64_str: str, signature: str, timestamp: str
) -> Optional[str]:
    payload = [
        "Fbv4je",
        (
            f'["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",'
            f'null,1,null,null,null,null,null,0,1],"X","X",1,[1,1,1],1,1,'
            f'null,0,0,null,0],"{base64_str}",{timestamp},"{signature}"]'
        ),
    ]
    body = "f.req=" + quote(json.dumps([[payload]]))
    try:
        r = requests.post(
            "https://news.google.com/_/DotsSplashUi/data/batchexecute",
            headers={
                "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
                "User-Agent": USER_AGENT,
            },
            data=body,
            timeout=TIMEOUT,
        )
        if not r.ok:
            return None
        text = r.text
        parts = text.split("\n\n")
        if len(parts) < 2:
            return None
        outer = json.loads(parts[1])
        inner = json.loads(outer[0][2])
        decoded = inner[1]
        if isinstance(decoded, str) and decoded.startswith("http"):
            return decoded
        return None
    except Exception as e:
        log(f"[batchexecute error] {e}")
        return None


def decode_google_url(google_url: str) -> Optional[str]:
    b = extract_base64(google_url)
    if not b:
        return None
    params = get_decoding_params(b)
    if not params:
        return None
    return decode_via_batchexecute(b, params["signature"], params["timestamp"])


def fetch_naver_news(
    keyword: str,
    client_id: str,
    client_secret: str,
    display: int = 100,
    sort: str = "date",
) -> list:
    try:
        r = requests.get(
            NAVER_API,
            headers={
                "X-Naver-Client-Id": client_id,
                "X-Naver-Client-Secret": client_secret,
                "User-Agent": USER_AGENT,
            },
            params={"query": keyword, "display": min(display, 100), "start": 1, "sort": sort},
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        return r.json().get("items", [])
    except Exception as e:
        log(f"[naver api error] {keyword}: {e}")
        return []


def strip_html(s: str) -> str:
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", "", s)
    s = (
        s.replace("&quot;", '"')
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&nbsp;", " ")
    )
    return s.strip()


def domain_of(url: str) -> Optional[str]:
    try:
        return urlparse(url).netloc.lower()
    except Exception:
        return None


def is_excluded_domain(url: str) -> bool:
    d = domain_of(url) or ""
    if d in EXCLUDE_DOMAINS:
        return True
    return any(d.endswith("." + ed) for ed in EXCLUDE_DOMAINS)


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
        log(f"[scrape error] {url}: {e}")
        return None, "scrape_failed"


def parse_pub_date(s: str) -> Optional[datetime]:
    if not s:
        return None
    try:
        dt = parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def within_window(pub: Optional[datetime], hours: int) -> bool:
    if not pub:
        return True
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    return pub >= cutoff


def collect(
    keywords: list,
    hours: int,
    max_per_keyword: int,
    naver_id: str,
    naver_secret: str,
    lang: str = "ko",
    no_scrape: bool = False,
) -> dict:
    articles: list = []
    stats = {
        "google_total": 0,
        "naver_total": 0,
        "decode_failed": 0,
        "scrape_failed": 0,
        "blocked": 0,
        "excluded_by_domain": 0,
    }
    seen_urls: set = set()

    for kw in keywords:
        log(f"\n=== keyword: {kw} (lang={lang}) ===")

        entries = fetch_google_rss(kw, lang)
        stats["google_total"] += len(entries)
        log(f"  google rss entries: {len(entries)}")
        gcount = 0
        for e in entries[:max_per_keyword]:
            pub_dt = parse_pub_date(e.get("published", ""))
            if not within_window(pub_dt, hours):
                continue
            google_url = e.get("link", "")
            decoded = decode_google_url(google_url)
            if not decoded:
                stats["decode_failed"] += 1
                continue
            if is_excluded_domain(decoded):
                stats["excluded_by_domain"] += 1
                continue
            if decoded in seen_urls:
                continue
            seen_urls.add(decoded)
            if no_scrape:
                body, status = None, "no_scrape"
            else:
                body, status = scrape_body(decoded)
                if status == "blocked":
                    stats["blocked"] += 1
                elif status == "scrape_failed":
                    stats["scrape_failed"] += 1
            articles.append(Article(
                source="google",
                keyword=kw,
                title=strip_html(e.get("title", "")),
                url=decoded,
                domain=domain_of(decoded),
                published_at=pub_dt.astimezone(KST).isoformat() if pub_dt else None,
                summary_or_description=strip_html(e.get("summary", "")),
                body=body,
                body_length=len(body) if body else 0,
                fetch_status=status,
            ))
            gcount += 1
            time.sleep(INTER_REQUEST_DELAY)
        log(f"  google collected: {gcount}")

        # Naver Open API는 한국어 뉴스만 — lang=ko일 때만 호출
        if lang == "ko" and naver_id and naver_secret:
            items = fetch_naver_news(kw, naver_id, naver_secret)
            stats["naver_total"] += len(items)
            log(f"  naver api items: {len(items)}")
            ncount = 0
            for it in items[:max_per_keyword]:
                pub_dt = parse_pub_date(it.get("pubDate", ""))
                if not within_window(pub_dt, hours):
                    continue
                url = it.get("originallink") or it.get("link")
                if not url:
                    continue
                if is_excluded_domain(url):
                    stats["excluded_by_domain"] += 1
                    continue
                if url in seen_urls:
                    continue
                seen_urls.add(url)
                if no_scrape:
                    body, status = None, "no_scrape"
                    desc = strip_html(it.get("description", ""))
                    if desc:
                        body = desc
                        status = "ok"
                else:
                    body, status = scrape_body(url)
                    if status == "blocked":
                        stats["blocked"] += 1
                    elif status == "scrape_failed":
                        stats["scrape_failed"] += 1
                        desc = strip_html(it.get("description", ""))
                        if desc:
                            body = desc
                            status = "ok"
                articles.append(Article(
                    source="naver",
                    keyword=kw,
                    title=strip_html(it.get("title", "")),
                    url=url,
                    domain=domain_of(url),
                    published_at=pub_dt.astimezone(KST).isoformat() if pub_dt else None,
                    summary_or_description=strip_html(it.get("description", "")),
                    body=body,
                    body_length=len(body) if body else 0,
                    fetch_status=status,
                ))
                ncount += 1
                time.sleep(INTER_REQUEST_DELAY)
            log(f"  naver collected: {ncount}")
        elif lang != "ko":
            log(f"  naver skipped (lang={lang}, Naver는 한국어만)")
        else:
            log("  naver skipped (no credentials)")

    return {
        "fetched_at": datetime.now(KST).isoformat(),
        "keywords": keywords,
        "hours": hours,
        "lang": lang,
        "articles": [asdict(a) for a in articles],
        "stats": stats,
    }


def load_env_file(path: str = ".env") -> dict:
    env: dict = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip()
    except FileNotFoundError:
        pass
    return env


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--keywords", required=True, help="comma-separated keywords")
    p.add_argument("--hours", type=int, default=24)
    p.add_argument("--max-per-keyword", type=int, default=30)
    p.add_argument("--no-scrape", action="store_true", default=False,
                   help="제목·RSS요약만 수집, 본문 스크랩 생략 (빠른 수집용)")
    p.add_argument(
        "--lang",
        default="ko",
        choices=list(GOOGLE_LANG_CONFIG.keys()),
        help="Google News 언어/지역. ko 외에는 Naver 건너뜀. "
             f"지원: {', '.join(GOOGLE_LANG_CONFIG.keys())}",
    )
    p.add_argument("--out", default=None, help="출력 파일 경로 (미지정 시 stdout)")
    args = p.parse_args()

    env = load_env_file()
    naver_id = os.environ.get("NAVER_CLIENT_ID") or env.get("NAVER_CLIENT_ID", "")
    naver_secret = os.environ.get("NAVER_CLIENT_SECRET") or env.get("NAVER_CLIENT_SECRET", "")

    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()]
    if not keywords:
        log("error: no keywords")
        sys.exit(2)

    if not naver_id or not naver_secret:
        log("warn: NAVER_CLIENT_ID/SECRET not set — Naver source will be skipped")

    result = collect(keywords, args.hours, args.max_per_keyword, naver_id, naver_secret, args.lang, args.no_scrape)
    output_json = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(output_json)
    else:
        print(output_json)


if __name__ == "__main__":
    main()
