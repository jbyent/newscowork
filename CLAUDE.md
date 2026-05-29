# News Cowork — 매일 뉴스 브리핑 자동화

## 1. 프로젝트 목적

매일 정해진 시각에 지정된 키워드로 **Google News + Naver News**를 검색하여
본문을 수집하고, 5가지 추천 기준에 따라 선별·추천하는 마크다운 보고서를
자동 생성한다. Claude Code Routine 또는 Claude Cowork Schedule이 실행 주체다.

데이터 수집(결정론)은 `fetch.py`가 담당하고, 추천 판단(LLM)은 Claude가
이 문서와 `config/policy.yaml`을 따라 직접 수행한다.

## 2. 사용 도구

### 2.1 `fetch.py`

뉴스 수집·디코딩·본문 스크랩까지 한 번에 처리하고 JSON으로 stdout에 출력.

**사용법**:
```bash
.venv\Scripts\python fetch.py --keywords "키워드1,키워드2" --hours 24 --max-per-keyword 30
```

**인자**:
- `--keywords`: 콤마로 구분한 키워드 목록 (필수)
- `--hours`: 시간 윈도우 — 최근 N시간 이내 발행 기사만 (기본 24)
- `--max-per-keyword`: 키워드당 수집 상한 (기본 30)
- `--lang`: Google News 언어/지역 (기본 `ko`). 지원: `ko`, `en`, `en-gb`, `fr`, `de`, `ja`, `zh`, `zh-tw`, `es`, `es-mx`. **`ko` 외에는 Naver 자동 스킵** (Naver는 한국어 뉴스만 제공)

**환경변수** (`.env`에서 자동 로드):
- `NAVER_CLIENT_ID`
- `NAVER_CLIENT_SECRET`

**출력 JSON 스키마**:
```json
{
  "fetched_at": "2026-05-08T07:00:00+09:00",
  "keywords": ["..."],
  "hours": 24,
  "articles": [
    {
      "source": "google" | "naver",
      "keyword": "...",
      "title": "...",
      "url": "https://원본-URL",
      "domain": "www.example.com",
      "published_at": "ISO 8601 KST",
      "summary_or_description": "...",
      "body": "본문 (최대 10000자) 또는 null",
      "body_length": 1842,
      "fetch_status": "ok" | "scrape_failed" | "blocked"
    }
  ],
  "stats": {
    "google_total": 0, "naver_total": 0,
    "decode_failed": 0, "scrape_failed": 0, "blocked": 0,
    "excluded_by_domain": 0
  }
}
```

**의존성**: `requests`, `beautifulsoup4`, `feedparser` (`.venv` 사용 권장)

> **Windows**: `.venv\Scripts\python` 사용. `/tmp/` 대신 `reports\articles_tmp.json` 사용.

### 2.2 `render.py`

선별 결과 JSON을 `templates/report.html.j2`로 HTML 보고서를 만든다.

**사용법**:
```bash
.venv\Scripts\python render.py --in reports/{date}.selection.json --out reports/{date}.html
```

**의존성**: `jinja2`

### 2.3 `config/policy.yaml`

추천 정책 — 매 실행마다 Claude가 읽고 적용. 키워드는 포함되지 않음
(키워드는 Routine prompt에서 직접 전달).

### 2.4 `templates/report.html.j2`

Jinja2 HTML 템플릿. 자체 CSS 포함 (외부 의존성 없음). 모바일·인쇄 대응.

## 3. 작업 흐름

1. **수집**: `fetch.py` 실행 → JSON 결과 수신
2. **사전 필터** (코드 단계, fetch.py가 이미 처리):
   - 도메인 블랙리스트 (블로그·커뮤니티 제외)
   - 시간 윈도우 적용
   - URL 중복 제거
3. **Claude 판단** (`config/policy.yaml` 참조):
   - 본문 길이 < 300자인 단신 제외
   - 제목 유사도 기반 dedup (같은 사건 1건만)
   - 5가지 추천 기준에 따라 종합 평가
   - 상위 N건 (기본 5건) 추천 선정
4. **선별 JSON 작성**: `reports/{run_id}.selection.json` (§5.1 스키마)
5. **HTML 렌더**: `render.py`로 `reports/{run_id}.html` 생성 (최종 산출물)
6. **로그**: `logs/{run_id}.log` (실행 통계 + 처리 실패 사유)

> **`{run_id}` 정의**: `YYYY-MM-DD-HHMM-{lang}` (KST 24시간 + 언어 코드). 예: `2026-05-08-0700-ko`, `2026-05-08-0700-en`, `2026-05-08-0700-ja`. 같은 시각에 여러 언어 라우틴이 실행되어도 파일이 충돌하지 않는다. 단일 언어만 운영한다면 `{lang}` 생략 가능.

## 4. 5가지 추천 기준

### 제외 (어느 하나라도 해당하면 후보 제거)
1. **B2C 홍보성 보도자료**: 개인 소비자를 대상으로 한 기업/제품 광고성 기사, 또는 시민 대상 정책 홍보 기사. 아래 기준으로 판단:
   - **제외 (B2C)**: 개인 소비자 구매 유도, 제품 스펙·가격 단순 나열, "지금 구매하세요", 대리점 안내, 이벤트·할인 홍보, 시민 대상 복지·생활 정책 안내
   - **포함 (B2B)**: 투자자 대상 기업가치·실적·전략 발표, 기업 대상 정책·규제·지원사업 안내, 기업 구독자 대상 산업 정보 제공 (globenewswire·businesswire·prnewswire 등 보도자료 배포 서비스도 B2B 내용이면 포함)
2. **단신**: 본문 300자 미만이고 `fetch_status`가 `ok`인 경우 제외 (사실상 제목 + 한두 줄).
   단, `fetch_status`가 `scrape_failed` 또는 `blocked`인 기사는 본문 길이 기준을 적용하지 않음.
   → 제목 + `summary_or_description`(RSS 요약)만으로 중요도를 판단해 선정 가능.
   → 선정 시 요약 bullet은 RSS 요약 기반으로 작성하고, `reason`에 "[본문 미수집]" 표시.
3. **동일 사건 중복**: 제목 유사도 높은 기사 그룹에서 1건만 채택 (가장 신뢰 매체·본문 충실)
4. **블로그·커뮤니티**: `fetch.py`에서 이미 사전 제외
5. **언론사 기획성 분석 기사**: 언론사가 자체 기획한 해설·칼럼·특집으로, 구체적 사실·수치·사건 없이 편집부의 주관적 견해·전망·해석이 중심인 경우 제외.
   - 제외 예시: "앞으로 반도체 산업은 어떻게 될까", "전문가들이 본 EV 미래", 기자 서명 칼럼, "OO 산업 심층 진단" 형태의 기획 시리즈
   - ※ 통계·데이터·복수 기업 실적 등 객관적 근거가 본문의 주를 이루면 아래 우선 1번으로 분류

### 우선 (다음 중 하나 이상에 부합하면 추천 가중)
1. **산업 동향·전망 (사실 근거 필수)**: 시장 조사 수치, 출하량·매출·점유율 통계, 복수 기업 실적 비교, 공신력 있는 기관 보고서 인용 등 객관적 데이터가 뒷받침된 동향 기사. 기자의 해석보다 데이터가 중심이어야 함.
2. **특정 브랜드 사실 보도**: 투자·실적·인사·사업 변경·M&A 등 사실 기반 보도
3. **신제품 발표 (객관 정보 포함)**: 사양, 시장 영향, 경쟁 비교 등이 충실한 발표 기사
   (단순 "출시했다" 통보는 홍보성으로 분류)

## 5. 보고서 포맷

### 5.1 선별 JSON (`reports/{run_id}.selection.json`)

> **⚠ JSON 작성 주의**: 기사 제목·요약·이유에 큰따옴표(`"`)가 포함된 경우 반드시 `\"`로 이스케이프할 것.
> 중국어 따옴표(`"`, `"`)나 일본어 괄호 등 유니코드 문자는 그대로 사용 가능하지만,
> ASCII 큰따옴표(`"`)가 문자열 안에 들어가면 JSON 파싱 오류 발생.

Claude가 fetch.py 결과에 5가지 기준을 적용한 후 작성하는 중간 산출물.
`render.py`가 이 JSON을 받아 HTML로 변환한다.

```json
{
  "date": "2026-05-08",
  "time": "07:00 KST",
  "keywords": ["전기차 배터리", "AI 반도체"],
  "hours": 24,
  "total": 26,
  "candidates": 11,
  "articles": [
    {
      "title": "...",
      "source_name": "서울경제",
      "domain": "sedaily.com",
      "url": "https://...",
      "published_at": "2026-05-07 17:33",
      "summary": ["bullet 1", "bullet 2", "bullet 3"],
      "reason": "5가지 기준 중 어디에 부합했는지 1~2줄"
    }
  ],
  "additional": [
    {"title": "...", "url": "...", "source": "...", "note": "..."}
  ],
  "errors": {
    "decode_failed": 0, "scrape_failed": 0, "blocked": 0, "excluded_by_domain": 0
  },
  "filter_stats": [
    "본문 < 300자 (단신): 4건",
    "키워드 적합도 부족: 7건",
    "..."
  ]
}
```

### 5.2 최종 HTML (`reports/{run_id}.html`)

`templates/report.html.j2`로 렌더링된 사용자 보고서. 브라우저·이메일·Claude 채팅
artifact에서 직접 표시 가능. 자체 완결형 (외부 CSS·JS 없음).

레이아웃: 헤더(키워드·기간·통계) → 추천 5건 카드 → 추가 후보 → 처리 실패 → 필터링 통계.

## 6. 오류 처리 정책

- 한 항목의 실패가 전체 작업을 중단시키지 않는다
- RSS/API 호출 실패 → 해당 키워드만 스킵하고 다음 진행
- Google 디코딩 실패 → 해당 기사 제외 + 통계에 기록
- 본문 스크랩 실패 → Naver는 description 폴백, Google은 RSS summary 폴백
- 폴백도 실패하면 보고서 "처리 실패 항목" 섹션에 기록
- 보고서는 **항상** 작성한다 (수집 0건이라도 그 사실을 명시)

## 7. 실행 제약

- 본문은 10,000자에서 잘림 (토큰 절약)
- 요청 간격 0.4s (rate limit 회피)
- 요청 타임아웃 15s
- 디코딩/스크랩은 직렬 처리 (병렬 시 차단 위험 ↑)
- 처리 시간 한도: 키워드 5개 × max 30 기준 약 5~8분
- 토큰 비용 절약을 위해 추천 5건 선정 후 본문은 보고서에 포함하지 않음 (요약만)

## 8. 스케줄 실행 (Routine/Cowork)

Routine/Schedule prompt 예시:

```
오늘의 키워드: 전기차 배터리, AI 반도체, OLED
조회 기간: 최근 24시간 (--hours 24)

CLAUDE.md와 config/policy.yaml에 따라:
1) {run_id} 결정: 현재 KST 시각을 YYYY-MM-DD-HHMM 형식으로
2) .venv\Scripts\python fetch.py --keywords "전기차 배터리,AI 반도체,OLED" --hours 24 --max-per-keyword 30 을 실행해 결과를 reports\articles_tmp.json 으로 저장
3) reports\articles_tmp.json 읽고 5가지 기준으로 5건 선별
4) 선별 결과를 reports\{run_id}.selection.json 으로 저장
5) .venv\Scripts\python render.py --in reports\{run_id}.selection.json --out reports\{run_id}.html 실행
6) HTML을 결과로 표시

({run_id} = YYYY-MM-DD-HHMM 형식, 예: 2026-05-08-0700)
```

Routine마다 다른 키워드/기간을 설정해 여러 시각에 다른 보고서를 받을 수 있다.

## 9. 디렉토리 구조

```
_newscowork/
├── CLAUDE.md              ← 본 문서 (Claude 자동 로드)
├── fetch.py               ← 수집·디코딩·스크랩 스크립트
├── render.py              ← 선별 JSON → HTML 렌더
├── requirements.txt       ← Python 의존성
├── .env                   ← Naver API 키 (gitignore)
├── .gitignore
├── .venv/                 ← Python 가상환경 (gitignore)
├── config/
│   └── policy.yaml        ← 추천 정책 (제외 도메인, 5가지 기준 등)
├── templates/
│   └── report.html.j2     ← Jinja2 HTML 템플릿
├── reports/               ← 실행별 보고서 ({run_id} = YYYY-MM-DD-HHMM KST)
│   ├── {run_id}.selection.json   ← Claude 중간 산출물
│   └── {run_id}.html             ← 최종 산출물
└── logs/                  ← 실행 로그
    └── {run_id}.log
```
