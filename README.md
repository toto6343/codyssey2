# AI 뉴스 트렌드 및 종합 분석 리포트

RSS/크롤링 수집 → 정제 → AI 분류/요약/감성분석 → 인사이트 분석 → 시각화/리포트 → 내보내기까지 이어지는
CLI 기반 데이터 파이프라인입니다.

## 1. 설치

```bash
python3 -m venv venv
source venv/bin/activate           # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 한글 폰트 (차트용, 리눅스만 필요할 수 있음)
sudo apt install fonts-nanum -y
rm -rf ~/.cache/matplotlib
```

## 2. API 키 설정

OpenRouter API 키는 절대 코드에 직접 적지 않고 환경변수로 관리합니다.

```bash
cp .env.example .env
# .env 파일 열어서 OPENROUTER_API_KEY 값 채우기
export $(cat .env | xargs)         # 또는 direnv/python-dotenv 사용
```

## 3. 설정 파일 (`config.json`)

- `rss.url`: 전자신문 AI·SW 섹션 RSS (`http://rss.etnews.com/04046.xml`)
- `crawling`: 방법 2(크롤링) 대상 URL. 사이트 구조가 바뀌면 `collector.py`의
  CSS 셀렉터(`soup.select(...)`)를 맞춰서 조정해야 합니다.
- `categories`: AI 뉴스 분류용 고정 카테고리 6종
- `keyword_extraction`: 인사이트 분석 시 추출할 키워드 개수 범위 (5~10개)
- `duplicate_policy`: `skip` 또는 `upsert`
- `logging`: `level`(기본 INFO)과 `file`(기본 `logs/pipeline.log`) 설정. 콘솔과 파일에
  동시에 `[레벨] 시각 | 로거명 | 메시지` 형식으로 기록되며, `main.py` 실행마다 로거가
  재설정되지 않도록 이미 핸들러가 붙어 있으면 재사용합니다.

## 4. 실행 순서 (예시)

```bash
# 1) 뉴스 수집 (RSS 기본, --method crawl 로 크롤링도 가능)
python main.py fetch --method rss --limit 20

# 2) 원본 -> 정제 데이터로 변환
python main.py clean

# 3) 카테고리 자동 분류 (AI 호출)
python main.py classify --limit 50

# 4) 미요약 뉴스 요약 (AI 호출)
python main.py summarize --unsummarized --limit 10

# 5) [보너스] 감성 분석 (긍정/부정/중립, AI 호출) + 분포 차트 생성
python main.py sentiment --limit 50

# 6) 기간/카테고리별 종합 인사이트 분석 (AI 호출)
python main.py analyze --date-from 2026-08-01 --date-to 2026-08-08

# 7) 리포트 생성 (콘솔 출력 + 파일 저장 + 차트 2종 PNG)
#    직전 analyze 실행이 없어도, DB에 저장된 가장 최근 insights 레코드를
#    자동으로 불러와 리포트에 포함시킵니다.
python main.py report --format md

# 8) 데이터 내보내기
python main.py export --format csv --status summarized
python main.py export --format excel

# [보너스] 목록/상세 조회
python main.py list --category "생성형AI·LLM" --limit 10
python main.py show --id 3
```

\> `classify`/`summarize`/`sentiment`는 순서에 엄격한 의존성이 없어 서로 바꿔 실행해도
\> 무방하지만, `report`가 카테고리·요약·감성 정보를 모두 활용하므로 `report` 이전에
\> 세 가지를 모두 한 번씩 실행하는 것을 권장합니다.

## 5. 정기 실행 스케줄링

### 5.1 Linux (cron)

매일 오전 8시에 수집 → 정제 → 분류 → 요약 → 감성분석을 자동 실행하는 예시입니다.

```bash
crontab -e
```

아래 줄을 추가 (경로는 실제 프로젝트 위치로 수정):

```
0 8 * * * cd /path/to/news_pipeline && /path/to/venv/bin/python main.py fetch --method rss --limit 30 >> logs/cron.log 2>&1
5 8 * * * cd /path/to/news_pipeline && /path/to/venv/bin/python main.py clean >> logs/cron.log 2>&1
10 8 * * * cd /path/to/news_pipeline && /path/to/venv/bin/python main.py classify --limit 30 >> logs/cron.log 2>&1
15 8 * * * cd /path/to/news_pipeline && /path/to/venv/bin/python main.py summarize --unsummarized --limit 30 >> logs/cron.log 2>&1
20 8 * * * cd /path/to/news_pipeline && /path/to/venv/bin/python main.py sentiment --limit 30 >> logs/cron.log 2>&1
```

환경변수(`OPENROUTER_API_KEY`)는 cron 셸에서는 로드되지 않으므로, 위 명령 앞에
`export OPENROUTER_API_KEY=...`를 붙이거나 `/etc/environment`에 등록해야 합니다.

### 5.2 Windows (`run_pipeline.bat` + `schtasks`, 실전 검증)

GUI 작업 스케줄러로 매번 5개 작업을 수동 등록하는 대신, wrapper 배치 스크립트 하나와
`schtasks` 명령줄로 등록하는 방식을 사용합니다. venv 대신 ****시스템 파이썬****을 직접
지정하는 것이 관리 포인트를 줄이는 데 더 안정적이었습니다 (작업 스케줄러가 별도 사용자
컨텍스트/세션에서 실행될 때 venv 활성화 스크립트가 기대대로 동작하지 않는 경우가 있었기
때문입니다).

****전제****
- 시스템 파이썬 경로: `C:\Python314\python.exe` (venv 미사용)
- 프로젝트 위치: `C:\path\to\news_pipeline`

#### 1) `run_pipeline.bat` 작성

`.env`를 직접 읽어 환경변수로 로드한 뒤 시스템 파이썬으로 `main.py`를 실행하는
래퍼입니다. 작업 스케줄러는 `.env` 파일이나 `set` 상속을 보장하지 않으므로, 이
스크립트가 매 실행마다 `.env`를 안전하게 파싱해서 주입합니다.

```bat
@echo off
setlocal enabledelayedexpansion

cd /d C:\path\to\news_pipeline

rem .env 파일을 한 줄씩 읽어 환경변수로 로드
rem 빈 줄과 '#'으로 시작하는 주석 줄은 건너뜀
for /f "usebackq eol=# tokens=1,* delims==" %%A in (".env") do (
    if not "%%A"=="" (
        set "%%A=%%B"
    )
)

C:\Python314\python.exe main.py %* >> logs\cron.log 2>&1
```

- `%*`로 받아, 등록할 각 작업이 `fetch`/`clean`/`classify`/`summarize`/`sentiment`
  중 어떤 서브커맨드와 옵션을 넘기든 그대로 전달되게 합니다.
- `eol=#`으로 주석 줄을 자동 스킵하므로 `.env.example`처럼 주석이 섞여 있어도 안전합니다.

#### 2) `schtasks`로 5개 작업 등록

관리자 권한 명령 프롬프트(또는 PowerShell)에서 순서대로 실행합니다. 시간은 5분 간격으로
분산해 이전 단계가 끝난 뒤 다음 단계가 시작되도록 합니다.

```bat
schtasks /create /tn "NewsPipeline_Fetch" ^
  /tr "\\"C:\path\to\news_pipeline\run_pipeline.bat\\" fetch --method rss --limit 30" ^
  /sc daily /st 08:00 /f

schtasks /create /tn "NewsPipeline_Clean" ^
  /tr "\\"C:\path\to\news_pipeline\run_pipeline.bat\\" clean" ^
  /sc daily /st 08:05 /f

schtasks /create /tn "NewsPipeline_Classify" ^
  /tr "\\"C:\path\to\news_pipeline\run_pipeline.bat\\" classify --limit 30" ^
  /sc daily /st 08:10 /f

schtasks /create /tn "NewsPipeline_Summarize" ^
  /tr "\\"C:\path\to\news_pipeline\run_pipeline.bat\\" summarize --unsummarized --limit 30" ^
  /sc daily /st 08:15 /f

schtasks /create /tn "NewsPipeline_Sentiment" ^
  /tr "\\"C:\path\to\news_pipeline\run_pipeline.bat\\" sentiment --limit 30" ^
  /sc daily /st 08:20 /f
```

등록 확인 및 삭제:

```bat
schtasks /query /tn "NewsPipeline_Fetch"
schtasks /delete /tn "NewsPipeline_Fetch" /f
```

#### 3) `/tr` 따옴표 함정

`schtasks /tr`에 실행 파일 경로와 인자를 함께 넘길 때, **경로에 공백이 없어도 전체를
한 번만 따옴표로 감싸면 안 됩니다.** 실제로 겪은 실패 사례는 이렇습니다.

```bat
rem 잘못된 예 — 전체를 통째로 하나의 따옴표로 감쌈
schtasks /create /tn "NewsPipeline_Fetch" /tr "C:\path\to\news_pipeline\run_pipeline.bat fetch --method rss --limit 30" /sc daily /st 08:00
```

이 경우 `schtasks`가 따옴표 안 문자열 전체(경로+인자)를 ****하나의 실행 파일 경로****로
해석을 시도하다가, 공백이 섞인 시점부터 실행 파일을 찾지 못해 등록은 되지만 실행 시
"지정된 파일을 찾을 수 없습니다" 류의 오류로 실패합니다.

****올바른 형태****는 바깥 따옴표(전체 `/tr` 값을 감싸는 것) 안에, 실행 파일 경로만 다시
이스케이프한 따옴표(`\\"...\\"`)로 한 번 더 감싸고, 인자는 그 안쪽 따옴표 밖에 두는
것입니다.

```bat
/tr "\\"C:\path\to\news_pipeline\run_pipeline.bat\\" fetch --method rss --limit 30"
```

- 바깥 큰따옴표: `/tr` 인자 전체(공백 포함)를 하나의 값으로 cmd에 전달하기 위함
- 안쪽 `\\"...\\"`: 실행 파일(`run_pipeline.bat`) 경로만을 별도로 감싸서, 작업 스케줄러가
  "여기까지가 실행 파일, 그 뒤부터는 인자"임을 정확히 구분하게 함
- 인자(`fetch --method rss --limit 30`)는 안쪽 따옴표 밖, 바깥 따옴표 안에 위치

경로 자체에 공백이 있는 경우(예: `C:\Program Files\\...`)에도 동일한 규칙이 적용됩니다.

#### 4) `.env` 상속 관련 주의

작업 스케줄러가 만드는 실행 세션은 로그온 셸의 환경변수를 상속하지 않으므로,
`OPENROUTER_API_KEY`를 시스템 환경변수로 등록해두는 방식에 의존하지 않는 것을
권장합니다. 대신 위 `run_pipeline.bat`처럼 스크립트가 매 실행 시 `.env`를 직접 읽어
그 프로세스 안에서만 유효한 환경변수로 주입하는 방식이 더 안정적이었습니다.

## 6. 프로젝트 구조

```
news_pipeline/
├── main.py           # CLI 엔트리포인트 (argparse 서브커맨드)
├── db.py             # SQLite 저장소 (raw_news / clean_news / insights)
├── collector.py       # 수집: RSS(feedparser) + 크롤링(BeautifulSoup)
├── cleaner.py         # 정제: 정규화, 날짜 통일, 결측값 처리
├── ai_client.py        # OpenRouter 연동: 요약/분류/감성분석/인사이트분석
├── reporter.py         # matplotlib 차트 + 리포트 텍스트 생성
├── exporter.py         # CSV / JSONL / Excel 내보내기
├── logger_config.py    # logging 설정
├── config.json          # 설정 (API 키 제외, 소스/카테고리/정책)
├── .env.example         # 환경변수 템플릿
├── requirements.txt
├── data/                # SQLite DB 파일
├── charts/              # 생성된 PNG 차트 (category_distribution / daily_trend / sentiment_distribution)
├── reports/             # 생성된 리포트 파일
├── exports/              # CSV/JSONL/Excel 내보내기 결과
└── samples/              # 실행 산출물 예시 (제출/검증용, 아래 참고)
    ├── charts/
    ├── reports/
    ├── exports/
    ├── data/
    │   └── news_sample.db   # raw_news/clean_news/insights 3개 테이블이 채워진 예시 DB
    └── logs/
        └── pipeline_sample.log   # INFO/WARNING/ERROR 레벨이 섞인 예시 로그
```

\> `data/`, `charts/`, `reports/`, `exports/`, `logs/`는 실행할 때마다 새로 생성·갱신되는
\> 런타임 산출 폴더라 `.gitignore`로 제외했습니다. 대신 파이프라인이 정상 동작한다는
\> 근거로 대표 산출물만 골라 `samples/`에 원본과 동일한 하위 구조(`charts/`, `reports/`,
\> `exports/`, `data/`, `logs/`)로 복사해 커밋합니다. DB와 로그 파일은 실제 실행 중
\> 생성된 원본 파일명(`news.db`, `pipeline.log`)과 구분되도록 `_sample` 접미사를 붙여
\> 저장했습니다.

## 7. 시각화·리포트·내보내기 상세 (`reporter.py`, `exporter.py`)

### 차트 (matplotlib, `charts/`)
- ****카테고리별 뉴스 수**** (`chart_category_distribution`): `category`가 없는 기사는 "미분류"로 묶어서 집계
- ****일자별 수집 추이**** (`chart_daily_trend`): `published_date` 기준 라인 차트
- ****[보너스] 감성 분포**** (`chart_sentiment_distribution`): 긍정(초록)/중립(회색)/부정(빨강) 순으로 정렬해 표시. `sentiment` 명령 실행 시 ****자동으로 함께 생성****되며(`report`를 별도로 실행할 필요 없음), `sentiment` 컬럼이 비어 있으면 "먼저 `sentiment` 명령을 실행하라"는 경고를 남기고 건너뜀
- 한글 폰트는 실제 설치된 폰트 목록(`NanumGothic`, `Malgun Gothic`, `AppleGothic`, `NanumBarunGothic`, `Noto Sans CJK KR`)을 순회하며 있는 것만 지정하고, 하나도 없으면 경고 로그만 남기고 기본 폰트로 계속 진행합니다.

### 리포트 (`reports/`)
- ****품질 지표****(`compute_quality_metrics`): 전체 건수, 요약 완료율, 카테고리 분류율, 평균 본문 길이 4가지
- ****TOP N 키워드****는 2단계 전략을 사용합니다.
  1\. 가장 최근 `insights` 레코드의 AI 추출 키워드를 실제 기사 제목/본문에서 몇 건이나 언급됐는지 다시 집계 (`top_n_from_ai_keywords`) — 기본 방식
  2\. 저장된 인사이트가 없거나, AI 키워드가 본문에서 한 건도 매칭되지 않으면 제목 단순 토큰화 방식(`top_n_keywords`)으로 자동 폴백. 이 방식은 "AI" 등 흔한 단어를 불용어로 제외하지만 정확도는 떨어지므로 어디까지나 폴백용
- `report` 명령은 직전에 `analyze`를 실행하지 않아도 DB에 저장된 ****가장 최근 insights 레코드****를 자동 조회해 리포트에 반영합니다.
- 콘솔 출력 + 파일 저장(TXT/MD, `save_report`)을 동시에 수행합니다.

### 내보내기 (`exports/`)
- 공통 컬럼 7종 고정: `id`, `title`, `link`, `category`, `published_date`, `sentiment`, `summary`
- ****CSV****: `utf-8-sig` 인코딩으로 저장해 엑셀에서 열 때 한글 깨짐 방지
- ****JSONL****: 한 줄에 기사 하나씩, `ensure_ascii=False`로 한글 유지
- ****Excel****: `openpyxl`로 워크시트 하나(`news`)에 헤더 + 데이터 순서대로 기록
- `export` 명령은 `--status`(summarized/unsummarized), `--category` 필터를 지원

\> 실제 실행 산출물 예시(차트 PNG, 리포트 MD, CSV/Excel 내보내기, 예시 DB, 예시 로그)는
\> `samples/` 폴더에서 확인할 수 있습니다. 리포트(MD)와 CSV는 서로 다른 시점에 실행한
\> 결과를 여러 건 남겨, 반복 실행에도 파이프라인이 안정적으로 동작함을 보여줍니다.

## 8. 데이터베이스 스키마 요약 (`db.py`)

SQLite 3개 테이블로 구성되며, 파이프라인 단계(raw → clean → insight)에 맞춰 분리되어 있습니다.

### `raw_news` — 수집 원본
| 컬럼 | 설명 |
|---|---|
| `id` | PK, 자동 증가 |
| `source_name` | 수집 소스명 |
| `fetch_method` | `rss` 또는 `crawl` |
| `title` / `description` | 원본 제목/본문. 크롤링(`fetch_from_crawl`)은 목록 페이지에서 본문을 얻지 못해 `description`이 항상 빈 문자열로 저장됨 |
| `link` | ****UNIQUE**** — 원본 단계부터 중복 감지 |
| `published_at` | 원문 발행 시각. 크롤링 수집 시에는 빈 문자열 |
| `fetched_at` | 수집 시각 (자동 기록) |

`link` UNIQUE 제약 덕분에 동일 기사를 재수집해도 `insert_raw_news`가 `IntegrityError`를 잡아 `None`을 반환하며 스킵합니다. 크롤링 쪽은 한 번 더 `collector.py` 내 `seen` set으로 같은 페이지 내 중복 링크를 걸러낸 뒤 DB로 넘깁니다.

### `clean_news` — 정제 데이터 (분석 대상)
| 컬럼 | 설명 |
|---|---|
| `id` | PK, 자동 증가 |
| `raw_id` | `raw_news.id` FK |
| `title` | `cleaner.normalize_text()`로 HTML 태그·중복 공백 제거 |
| `content` | 정제된 `description`. ****비어 있으면 `title`로 대체****(결측값 처리) — 크롤링 기사는 본문이 없으므로 사실상 항상 제목이 content가 됨 |
| `link` | UNIQUE. `title`/`link` 둘 중 하나라도 없으면 `clean_item()`이 `None`을 반환해 해당 기사는 정제 단계에서 스킵됨 |
| `published_date` | `YYYY-MM-DD`로 정규화. RFC822(`parsedate_to_datetime`) → `%Y-%m-%d`/`%Y.%m.%d`/`%Y/%m/%d` 순으로 파싱 시도, 전부 실패하면 ****오늘 날짜로 대체****하고 WARNING 로그 남김 |
| `category` | `classify` 명령이 채움 (고정 카테고리, collector/cleaner 단계에서는 미설정) |
| `sentiment` | `sentiment` 명령이 채움 (긍정/부정/중립) |
| `summary` / `summarized_at` | `summarize` 명령이 채움 |
| `cleaned_at` | 정제 처리 시각 |

`upsert_clean_news`가 `duplicate_policy`(`skip`/`upsert`)에 따라 기존 `link` 존재 시 스킵하거나 `title`/`content`/`category`/`published_date`를 갱신합니다.

### `insights` — 인사이트 분석 결과
| 컬럼 | 설명 |
|---|---|
| `id` | PK, 자동 증가 |
| `date_from` / `date_to` | 분석 대상 기간 |
| `category` | 분석 대상 카테고리 (전체 분석 시 NULL) |
| `news_count` | 분석에 사용된 기사 수 |
| `trends` | 주요 트렌드 |
| `keywords` | 동적 추출 키워드 (5~10개) |
| `common_and_diff` | 공통점/차이점 |
| `implications` | 시사점 |
| `raw_response` | AI 원본 응답 (디버깅/재현용) |
| `created_at` | 분석 실행 시각 |

`analyze` 실행마다 새 레코드가 쌓이며, `report` 명령은 ****가장 최근 레코드****를 조회해 리포트에 반영합니다.

\> 참고: 스키마는 `CREATE TABLE IF NOT EXISTS`로 생성되므로 기존 DB 파일에 새 컬럼이 자동 추가되지 않습니다. `_migrate()`가 `common_and_diff` 컬럼 존재 여부를 확인해 없으면 `ALTER TABLE`로 추가하는 최소 마이그레이션을 수행합니다.

### 데이터 흐름 요약
```
collector.py (fetch_news)
  └─ RSS(feedparser) / 크롤링(BeautifulSoup) → raw_news (link UNIQUE로 1차 중복 제거)
        ↓
cleaner.py (clean_item)
  └─ 텍스트 정규화, 날짜 정규화, 필수 필드 검증 → clean_news (title/link 없으면 스킵)
        ↓
ai_client.py (classify / summarize / sentiment)
  └─ category / summary / sentiment 컬럼을 순차적으로 채움
        ↓
insights (analyze) → reporter.py (report)
```

## 9. 키워드/카테고리 설계 메모

- ****AI 분류 카테고리(고정 6종)****: 생성형AI·LLM / AI 인프라·반도체 / AI 정책·규제 /
  산업 AI 활용 / AI 스타트업·투자 / AI 보안·윤리 — `classify` 명령이 매 기사를
  이 중 하나로 분류합니다. (RSS 소스가 AI 단일 섹션이라 카테고리 다양성은
  이 AI 분류 단계에서 만들어집니다.)
  - `classify_category()`는 모델 응답 문자열에 6종 카테고리 이름이 포함되는지 검사해서
    매칭되는 첫 카테고리를 채택합니다. 모델이 목록에 없는 답을 하면(오분류·형식 이탈 등)
****`"기타"`로 폴백****하고 WARNING 로그를 남깁니다. 즉 `clean_news.category`에는
    설정된 6종 외에 `"기타"`가 7번째 값으로 존재할 수 있습니다.
- ****인사이트 키워드(동적, 5~10개)****: `analyze` 명령 실행 시마다 대상 기간의
  뉴스를 종합해서 AI가 새로 추출합니다. 고정 리스트가 아니며, 개수 범위는
  `config.json`의 `keyword_extraction.min_keywords`/`max_keywords`(기본 5~10)로 조정합니다.
- ****감성 분류(3-class)****: `sentiment` 명령은 긍정/부정/중립 3가지로 분류합니다.
  사실 전달 위주의 보도(정책 발표, 통계 인용 등)를 억지로 긍정/부정에 몰아넣지 않기 위해
  중립 라벨을 유지합니다. `analyze_sentiment()`도 classify와 동일한 패턴으로,
  응답에 세 라벨 중 어느 것도 포함되지 않으면 ****`"중립"`으로 안전하게 폴백****합니다.
- ****인사이트 분석 응답 형식****: `analyze_insights()`는 `trends`/`keywords`/
  `common_and_diff`/`implications` 4개 키를 가진 순수 JSON 응답을 요구합니다.
  모델이 코드블록(` ``` `)으로 감싸 응답하는 경우를 대비해 앞뒤 백틱을 벗겨내고 파싱하며,
  그래도 JSON 파싱에 실패하면 4개 필드를 모두 빈 값으로 채운 뒤 원본 응답(`raw_response`)만
  `insights` 테이블에 저장해 디버깅할 수 있게 합니다.
- ****OpenRouter 호출 공통 처리****: `summarize`/`classify`/`sentiment`/`analyze` 모두
  `_call_openrouter()`를 공유하며, 타임아웃·요청 실패·응답 파싱 실패 시
  `config.json`의 `max_retries`(기본 2회)만큼 지수적 백오프(`1.5 * 시도횟수`초 대기) 후
  재시도하고, 최종 실패 시 `OpenRouterError`를 발생시킵니다.

## 10. AI 뉴스 요약 기능 테스트 및 고도화

`ai_client.py`의 `summarize_text()`를 대상으로 기존 요약 기능의 정상 동작 여부를 확인한 뒤, 요약 결과의 사실성과 일관성을 높이기 위해 프롬프트를 개선했습니다.

### 10.1 기존 기능 테스트

먼저 기존 OpenRouter 기반 뉴스 요약 기능이 정상적으로 호출되고 DB에 저장되는지 확인했습니다.

```bash
python main.py summarize --unsummarized --limit 1
python main.py summarize --id 49
python main.py show --id 49
```

테스트 결과 OpenRouter API 호출, 요약문 생성, SQLite 저장 및 `show` 명령을 통한 결과 조회가 정상적으로 동작하는 것을 확인했습니다.

추가로 여러 기사에 대해 동일하게 동작하는지 확인하기 위해 아래 명령어로 3건을 연속 테스트했습니다.

```bash
python main.py summarize --unsummarized --limit 3
```

테스트 대상 ID 49, 50, 51, 52 기사 모두 오류 없이 정상적으로 요약되었습니다.

### 10.2 기존 요약 프롬프트

기존 요약 기능은 뉴스의 핵심 내용을 2~3문장으로 간결하게 요약하도록 구성되어 있었습니다.

```text
너는 한국어 뉴스 요약 전문가야.
핵심만 간결하게 2~3문장으로 요약해.
```

기본적인 요약 기능은 정상적으로 수행했지만, 기사에 포함된 주요 수치나 기관명 등 핵심 정보의 보존 여부와 출력 형식의 일관성을 좀 더 명확하게 제어할 필요가 있다고 판단했습니다.

### 10.3 요약 프롬프트 개선

요약 품질을 높이기 위해 다음 기준을 프롬프트에 추가했습니다.

- 기사에 명시된 사실만 사용
- 기사에 없는 정보나 추측 추가 금지
- 핵심 인물, 기업, 기관명 유지
- 중요한 숫자, 날짜, 금액 최대한 보존
- 개인적인 평가나 과도한 해석 제한
- 불필요한 수식어 및 반복 표현 제거
- 출력 형식을 2문장 중심으로 통일

개선된 프롬프트의 핵심 구조는 다음과 같습니다.

```text
너는 한국어 뉴스 요약 전문가야.
기사에 명시된 사실만 사용하고 추측하거나 새로운 정보를 추가하지 마.
핵심 사건, 주요 인물·기업·기관, 중요한 수치·날짜·금액을 우선적으로 보존해.
불필요한 수식어와 반복 표현은 제거하고 반드시 자연스러운 한국어 2문장으로 요약해.

요약 규칙:
1. 반드시 2문장으로 작성
2. 기사에 없는 내용은 추가하지 않기
3. 핵심 인물·기업·기관명이 있으면 유지
4. 중요한 숫자, 날짜, 금액이 있으면 가능한 한 유지
5. 개인적인 평가나 과도한 해석은 넣지 않기
6. 불필요한 서두 없이 요약문만 출력
```

### 10.4 테스트 결과

프롬프트 개선 후 여러 기사를 다시 요약하여 결과를 확인했습니다.

| 확인 항목 | 결과 |
|---|---|
| OpenRouter API 정상 호출 | 정상 |
| 요약 결과 DB 저장 | 정상 |
| 여러 기사 연속 요약 | 정상 |
| 핵심 기관·인물 정보 유지 | 확인 |
| 숫자·금액 등 핵심 수치 유지 | 확인 |
| 불필요한 해석 감소 | 확인 |
| 요약 형식 일관성 | 기존 대비 개선 |

실제 테스트 과정에서 기사에 포함된 `57개 대학`, `1088명`, `13억3000만원`, `17억1000만원`, `140%`, `1,500명 이상` 등의 핵심 수치가 요약문에서도 유지되는 것을 확인했습니다.

이를 통해 단순히 문장을 짧게 만드는 요약보다, 뉴스의 핵심 사실과 정량 정보를 유지하는 방향으로 요약 품질을 개선했습니다.

### 10.5 실행 예시

```bash
python main.py summarize --unsummarized --limit 3
python main.py summarize --id 49
python main.py show --id 49
```

AI 요약 기능은 `classify`, `sentiment`, `analyze`와 동일하게 `_call_openrouter()`를 공통으로 사용하며, API 호출 실패 시 설정된 재시도 정책과 로깅 기능을 그대로 활용합니다.

## 11. 프로젝트 관리

GitHub Projects 보드로 마일스톤 4단계에 걸쳐 이슈 기반으로 작업을 진행했습니다.

- Issues: https://github.com/codyssey2/codyssey_a2_2/issues
- Milestones: https://github.com/codyssey2/codyssey_a2_2/milestones
- Project Board: https://github.com/orgs/codyssey2/projects/5

| 마일스톤 | 목표 | 상태 |
|---|---|---|
| M1. 기반 구축 | config, DB 스키마, logging — fetch로 raw 저장소에 데이터가 쌓이는 상태 | ✅ 완료 |
| M2. 핵심 파이프라인 | fetch, clean — CLI로 fetch→clean이 끊김없이 연결 | ✅ 완료 |
| M3. AI + 산출물 | AI 요약/분석, 시각화, 리포트, 내보내기 — 실제 인사이트가 담긴 리포트 생성 | ✅ 완료 |
| M4. 통합 및 마감 | CLI 통합 테스트, 보너스, README 정리 | ✅ 완료 |

라벨은 `module:*`(담당 모듈), `priority:*`(우선순위) 체계로 관리했으며, 이슈별 완료 기준을
체크리스트로 명시해 진행 상황을 추적했습니다.

### 11.1 팀원별 역할

| 이름 | 담당 업무 |
|---|---|
| 김우혁 | 프로젝트 구조 설계, GitHub Issue/Projects 관리, SETUP·CLEAN·EXPORT·CLI·BONUS 일부 개발 및 전체 통합 테스트 |
| 최주현 | RSS/뉴스 API 연동, 크롤링, Timeout 및 에러 처리 |
| 서준용 | AI 요약 프롬프트, `summarize` 커맨드, 재시도/Skip, 감성 분석, README |
| 이원규 | 트렌드·키워드·시사점 분석, Matplotlib 시각화, 품질지표·TOP N·리포트 생성 |

영역별로 다시 정리하면 다음과 같습니다.

| 영역 | 담당 | 주요 업무 |
|---|---|---|
| 프로젝트 관리 | 김우혁 | 개발 범위 정의, Issue 설계, 업무 배분, 칸반 관리, 통합 테스트 |
| SETUP | 김우혁 | `config.json` 스키마, SQLite 스키마, logging 모듈 |
| FETCH | 최주현 | RSS/뉴스 API, 크롤링, Timeout/에러 처리 |
| CLEAN | 김우혁 | 텍스트 정규화, 필수 필드 검증, 날짜 통일, 결측값, 중복 처리 |
| AI 요약 | 서준용 | 요약 프롬프트, `summarize`, 재시도/Skip |
| AI 분석 | 이원규 | 트렌드·키워드·시사점 분석 |
| VIZ | 이원규 | Matplotlib 차트 2종 |
| REPORT | 이원규 | 품질지표, TOP N, 리포트 |
| EXPORT | 김우혁 | CSV/JSONL/Excel Export |
| CLI | 김우혁 | argparse 서브커맨드 통합 테스트 |
| BONUS | 김우혁 / 서준용 | `list/show`, cron 문서화 / 감성 분석 |
| DOC | 서준용 | README 정리 |

### 11.2 김우혁 담당 업무 상세 (Project Leader · Backend / Data Pipeline)

프로젝트 리더로서 AI 뉴스 트렌드 파이프라인의 전체 개발 범위를 설계하고 GitHub Issues 및
Projects를 활용해 업무를 세분화·배분·관리했습니다. 또한 데이터 파이프라인의 기반이 되는
설정·DB·전처리부터 결과 Export와 CLI 통합 테스트까지 직접 구현했습니다.

**1) 프로젝트 설계 및 개발 관리**
- 전체 기능을 `SETUP → FETCH → CLEAN → AI → VIZ → REPORT → EXPORT → CLI` 단계로 구조화
- 기능 단위로 GitHub Issue를 작성하여 총 20개 작업으로 세분화
- GitHub Projects 칸반 보드를 구성하고 작업 상태 및 진행 상황 관리
- 팀원별 담당 업무 배분 및 작업 진행 상황 관리
- 기능 간 의존성을 고려한 개발 순서 및 통합 과정 관리, 개별 기능 구현 이후 전체 파이프라인 통합 및 테스트 관리

**2) 프로젝트 초기 구조 설계 — SETUP** (담당 Issue #1~#3)
- `config.json` 스키마 설계, SQLite 데이터베이스 스키마 설계, 프로젝트 전반의 logging 모듈 구성
- 애플리케이션 설정과 데이터 저장 구조를 정의하여 이후 데이터 파이프라인 개발의 기반 구축

**3) 뉴스 데이터 전처리 — CLEAN** (담당 Issue #7~#9)
- 뉴스 텍스트 정규화 및 필수 필드 검증, 날짜 형식 표준화 및 결측값 처리
- 중복 뉴스 데이터 처리 정책 설계 및 `skip`/`upsert` 방식의 중복 처리 기준 적용
- 수집 단계에서 들어오는 서로 다른 형태의 뉴스 데이터를 분석 가능한 형태로 표준화

**4) 결과 데이터 Export — EXPORT** (담당 Issue #15)
- 분석 결과를 CSV, JSONL, Excel 형식으로 Export할 수 있도록 구현
- 사용 목적에 따라 다양한 형태의 결과 데이터를 활용할 수 있도록 출력 형식 지원

**5) CLI 통합 테스트 — CLI** (담당 Issue #16)
- argparse 기반 서브커맨드 통합 테스트
- 데이터 수집 → 전처리 → 분석 → 결과 생성 과정의 CLI 실행 흐름 검증

**6) 확장 기능 — BONUS** (담당 Issue #17, #19)
- `list`/`show` 조회 커맨드 구현
- cron 기반 자동 실행을 위한 스케줄링 문서화

**핵심 기여**
- 20개 Issue 기반의 작업 구조 설계 및 GitHub Projects 칸반 관리
- 프로젝트 초기 구조 및 데이터 저장 구조 설계
- 뉴스 데이터 전처리 파이프라인 구현
- CSV/JSONL/Excel Export 기능 구현
- CLI 통합 테스트 및 전체 파이프라인 검증
- 팀원별 개발 영역을 조율하고 개별 기능을 최종 결과물로 통합

## 12. 구현 범위 체크리스트

****필수 요구사항****
- [x] RSS + 크롤링 두 가지 수집 방식, HTTP 타임아웃/오류 처리
- [x] raw/clean 분리 저장, skip/upsert 중복 정책
- [x] AI 요약 (`--all`/`--id`/`--unsummarized`), 실패 시 로깅 후 스킵
- [x] AI 요약 프롬프트 고도화 및 다건 테스트
- [x] AI 인사이트 분석 (트렌드/키워드/공통점·차이점/시사점 4항목), 저장 및 재조회
- [x] matplotlib 차트 2종 이상 (카테고리별, 일자별) + 한글 폰트
- [x] 리포트: 품질지표 2개 이상, TOP N, AI 인사이트 포함, 콘솔+파일(TXT/MD)
- [x] 내보내기 2개 이상 포맷 (CSV/JSONL/Excel)
- [x] config.json + logging(INFO/WARNING/ERROR)
- [x] SQLite 영구 저장, 8개 모듈로 분리

****보너스****
- [x] `list`/`show` 조회 CLI (카테고리/날짜 필터링, 페이지네이션)
- [x] 감성 분석 (긍정/부정/중립) + 분포 차트 시각화
- [x] 정기 실행 스케줄링 안내 (cron + Windows `run_pipeline.bat`/`schtasks`, 본 문서 5절)