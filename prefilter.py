#!/usr/bin/env python3
"""
prefilter.py — 코드 기반 사전 필터

merge_slim.py 결과(수백~천 건)를 Claude 선별 전에
~150건으로 압축. 아래 순서로 처리:
  1. 발행시각 기준 최신순 정렬
  2. URL 기준 중복 제거 (혹시 남은 것)
  3. 제목 앞 30자 기준 중복 제거
  4. 언어별 상한 적용 (--per-lang, 기본 40)
  5. 우선 도메인 상위 배치

사용법:
  .venv\Scripts\python prefilter.py \
    --in  reports\{run_id}_slim.json \
    --out reports\{run_id}_candidates.json \
    --priority-domains config\policy.yaml \
    --per-lang 40
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from datetime import datetime, timezone

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def load_priority_domains(policy_path: str) -> set:
    """policy.yaml에서 priority_domains 읽기 (yaml 미설치 대비 직접 파싱)"""
    domains = set()
    try:
        in_block = False
        with open(policy_path, encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if stripped.startswith("priority_domains:"):
                    in_block = True
                    continue
                if in_block:
                    if stripped.startswith("-"):
                        d = stripped.lstrip("- ").strip()
                        if d:
                            domains.add(d)
                    elif stripped and not stripped.startswith("#") and ":" in stripped:
                        break  # 다음 섹션 시작
    except Exception as e:
        log(f"[warn] policy.yaml 로드 실패: {e}")
    return domains


def parse_dt(s: str):
    if not s:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return datetime.min.replace(tzinfo=timezone.utc)


def title_key(title: str) -> str:
    """제목 앞 30자(공백 제거)로 중복 감지"""
    return title.replace(" ", "").replace("　", "")[:30].lower()


def main() -> None:
    p = argparse.ArgumentParser(description="슬림 파일 사전 필터")
    p.add_argument("--in", dest="input", required=True, help="slim.json 경로")
    p.add_argument("--out", required=True, help="candidates.json 출력 경로")
    p.add_argument("--priority-domains", dest="policy", default="config/policy.yaml",
                   help="policy.yaml 경로 (priority_domains 읽기)")
    p.add_argument("--per-lang", type=int, default=40,
                   help="언어별 최대 후보 수 (기본 40, 4개 언어 × 40 = 최대 160)")
    args = p.parse_args()

    with open(args.input, encoding="utf-8") as f:
        articles = json.load(f)

    log(f"입력: {len(articles)}건")

    priority_domains = load_priority_domains(args.policy)
    log(f"우선 도메인: {len(priority_domains)}개")

    # 1. 발행시각 기준 내림차순 정렬 (최신 우선), 우선 도메인 상위 배치
    def sort_key(a):
        is_priority = 1 if (a.get("domain") or "") in priority_domains else 0
        dt = parse_dt(a.get("published_at", ""))
        return (-is_priority, -dt.timestamp())

    articles.sort(key=sort_key)

    # 2. URL 중복 제거
    seen_urls: set = set()
    deduped_url = []
    for a in articles:
        url = a.get("url") or ""
        if url and url not in seen_urls:
            seen_urls.add(url)
            deduped_url.append(a)
    log(f"URL 중복 제거 후: {len(deduped_url)}건")

    # 3. 제목 앞 30자 중복 제거
    seen_titles: set = set()
    deduped_title = []
    for a in deduped_url:
        tk = title_key(a.get("title", ""))
        if tk and tk not in seen_titles:
            seen_titles.add(tk)
            deduped_title.append(a)
    log(f"제목 중복 제거 후: {len(deduped_title)}건")

    # 4. 언어별 상한 적용
    from collections import defaultdict
    lang_buckets: dict = defaultdict(list)
    for a in deduped_title:
        lang_buckets[a.get("lang", "?")].append(a)

    candidates = []
    for lang, arts in lang_buckets.items():
        selected = arts[:args.per_lang]
        log(f"  {lang}: {len(arts)}건 → {len(selected)}건 선택")
        candidates.extend(selected)

    log(f"최종 후보: {len(candidates)}건")

    out = {
        "total_input": len(articles),
        "total_candidates": len(candidates),
        "lang_stats": {lang: len(arts[:args.per_lang]) for lang, arts in lang_buckets.items()},
        "articles": candidates,
    }

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print(f"완료: {len(candidates)}건 → {args.out}")


if __name__ == "__main__":
    main()
