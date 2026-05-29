#!/usr/bin/env python3
"""
render.py — 추천 보고서 JSON을 HTML로 렌더링

입력: 추천 결과 JSON (Claude가 fetch.py 결과를 받아 5가지 기준 적용 후 생성)
출력: HTML 파일 (또는 stdout)

사용법:
  # stdin → stdout
  cat selection.json | python3 render.py > reports/2026-05-08.html

  # 파일 → 파일
  python3 render.py --in selection.json --out reports/2026-05-08.html

선택 결과 JSON 스키마:
{
  "date": "2026-05-08",
  "time": "13:28 KST",                     // optional
  "keywords": ["전기차 배터리", "AI 반도체"],
  "hours": 24,
  "total": 26,                              // 수집 총건수
  "candidates": 11,                         // Claude 필터 후 후보
  "articles": [                             // 추천 N건
    {
      "title": "...",
      "source_name": "서울경제",
      "domain": "sedaily.com",
      "url": "https://...",
      "published_at": "2026-05-07 17:33",
      "summary": ["bullet 1", "bullet 2", "bullet 3"],
      "reason": "..."
    }
  ],
  "additional": [                           // 추가 후보 (옵션)
    {"title": "...", "url": "...", "source": "...", "note": "..."}
  ],
  "errors": {                               // fetch.py stats
    "decode_failed": 0, "scrape_failed": 0, "blocked": 0, "excluded_by_domain": 0
  },
  "filter_stats": [                         // Claude 단계 탈락 사유 (옵션)
    "본문 < 300자 (단신): 4건",
    ...
  ]
}
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

TEMPLATE_DIR = Path(__file__).parent / "templates"
DEFAULT_TEMPLATE = "report.html.j2"


def render(data: dict, template_name: str = DEFAULT_TEMPLATE) -> str:
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    tpl = env.get_template(template_name)
    return tpl.render(**data)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--in", dest="infile", help="input JSON file (default: stdin)")
    p.add_argument("--out", dest="outfile", help="output HTML file (default: stdout)")
    p.add_argument("--template", default=DEFAULT_TEMPLATE)
    args = p.parse_args()

    if args.infile:
        with open(args.infile, encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = json.load(sys.stdin)

    # default fields
    data.setdefault("additional", [])
    data.setdefault("filter_stats", [])
    data.setdefault("errors", {
        "decode_failed": 0, "scrape_failed": 0, "blocked": 0, "excluded_by_domain": 0
    })

    html = render(data, args.template)

    if args.outfile:
        Path(args.outfile).write_text(html, encoding="utf-8")
        print(f"wrote {args.outfile} ({len(html):,} chars)", file=sys.stderr)
    else:
        sys.stdout.write(html)


if __name__ == "__main__":
    main()
