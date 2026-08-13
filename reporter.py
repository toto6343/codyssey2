"""시각화 및 리포트 생성 모듈

- matplotlib 차트 2종: 카테고리별 뉴스 수, 일자별 수집 추이
- 콘솔/파일(TXT, MD) 리포트: 품질지표 2개+, TOP N 1개+, AI 인사이트 포함
"""
import logging
from collections import Counter
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

logger = logging.getLogger("news_pipeline")


def _apply_korean_font():
    """한글 폰트 적용. 실제 설치된 폰트만 골라서 지정하고, 없으면 경고 후 기본 폰트로 진행."""
    import matplotlib.font_manager as fm

    installed = {f.name for f in fm.fontManager.ttflist}
    candidates = ["NanumGothic", "Malgun Gothic", "AppleGothic", "NanumBarunGothic", "Noto Sans CJK KR"]

    for name in candidates:
        if name in installed:
            plt.rcParams["font.family"] = name
            plt.rcParams["axes.unicode_minus"] = False
            return

    plt.rcParams["axes.unicode_minus"] = False
    logger.warning(
        "설치된 한글 폰트를 찾지 못했습니다. 차트의 한글이 깨질 수 있습니다. "
        "리눅스: `sudo apt install fonts-nanum -y` 후 "
        "`rm -rf ~/.cache/matplotlib`로 캐시를 지우고 재실행하세요."
    )


def chart_category_distribution(rows, out_path="charts/category_distribution.png"):
    _apply_korean_font()
    counter = Counter(r["category"] or "미분류" for r in rows)
    if not counter:
        logger.warning("카테고리 분포 차트: 데이터 없음")
        return None

    labels, values = zip(*counter.most_common())
    plt.figure(figsize=(8, 5))
    plt.bar(labels, values, color="#4C72B0")
    plt.title("카테고리별 뉴스 수")
    plt.ylabel("건수")
    plt.xticks(rotation=30, ha="right")
    plt.tight_layout()
    plt.savefig(out_path, dpi=120)
    plt.close()
    logger.info(f"카테고리별 뉴스 수 차트 저장: {out_path}")
    return out_path


def chart_sentiment_distribution(rows, out_path="charts/sentiment_distribution.png"):
    """[보너스] 감성(긍정/부정/중립) 분포 차트"""
    _apply_korean_font()
    counter = Counter(r["sentiment"] for r in rows if r["sentiment"])
    if not counter:
        logger.warning("감성 분포 차트: 데이터 없음 (먼저 `sentiment` 명령을 실행하세요)")
        return None

    order = ["긍정", "중립", "부정"]
    labels = [l for l in order if l in counter] + [l for l in counter if l not in order]
    values = [counter[l] for l in labels]
    colors = {"긍정": "#55A868", "중립": "#8C8C8C", "부정": "#C44E52"}
    bar_colors = [colors.get(l, "#4C72B0") for l in labels]

    plt.figure(figsize=(6, 5))
    plt.bar(labels, values, color=bar_colors)
    plt.title("뉴스 감성 분포")
    plt.ylabel("건수")
    plt.tight_layout()
    plt.savefig(out_path, dpi=120)
    plt.close()
    logger.info(f"감성 분포 차트 저장: {out_path}")
    return out_path


def chart_daily_trend(rows, out_path="charts/daily_trend.png"):
    _apply_korean_font()
    counter = Counter(r["published_date"] for r in rows if r["published_date"])
    if not counter:
        logger.warning("일자별 추이 차트: 데이터 없음")
        return None

    dates = sorted(counter.keys())
    values = [counter[d] for d in dates]
    plt.figure(figsize=(8, 5))
    plt.plot(dates, values, marker="o", color="#DD8452")
    plt.title("일자별 뉴스 수집 추이")
    plt.ylabel("건수")
    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()
    plt.savefig(out_path, dpi=120)
    plt.close()
    logger.info(f"일자별 수집 추이 차트 저장: {out_path}")
    return out_path


def compute_quality_metrics(rows) -> dict:
    """품질 지표 2개 이상: 요약 완료율, 카테고리 분류율, 평균 본문 길이"""
    total = len(rows)
    if total == 0:
        return {"total": 0, "summary_rate": 0, "category_rate": 0, "avg_content_len": 0}

    summarized = sum(1 for r in rows if r["summary"])
    categorized = sum(1 for r in rows if r["category"])
    avg_len = sum(len(r["content"] or "") for r in rows) / total

    return {
        "total": total,
        "summary_rate": round(summarized / total * 100, 1),
        "category_rate": round(categorized / total * 100, 1),
        "avg_content_len": round(avg_len, 1),
    }


def top_n_keywords(rows, n=10) -> list[tuple[str, int]]:
    """[폴백용] 제목 기준 단순 토큰화로 TOP N 키워드 집계.
    AI 인사이트가 없을 때만 사용 (품질이 떨어지는 방식이라 기본값 아님)."""
    import re
    counter = Counter()
    stopwords = {"AI", "인공지능", "위한", "관련", "대한", "이번", "통해"}
    for r in rows:
        tokens = re.findall(r"[가-힣A-Za-z0-9]{2,}", r["title"] or "")
        for t in tokens:
            if t not in stopwords:
                counter[t] += 1
    return counter.most_common(n)


def top_n_from_ai_keywords(rows, ai_keywords: list[str], n=10) -> list[tuple[str, int]]:
    """analyze 단계에서 AI가 추출한 핵심 키워드를, 실제 수집된 기사(제목+본문)에서
    몇 건이나 언급됐는지 세어서 TOP N으로 재구성. 제목 단순 토큰화보다 훨씬 의미있는 집계."""
    counter = Counter()
    for kw in ai_keywords:
        kw_clean = kw.strip()
        if not kw_clean:
            continue
        count = sum(
            1 for r in rows
            if kw_clean in (r["title"] or "") or kw_clean in (r["content"] or "")
        )
        if count > 0:
            counter[kw_clean] = count
    return counter.most_common(n)


def build_report_text(rows, metrics: dict, top_keywords: list, insight: dict | None) -> str:
    lines = []
    lines.append("=== AI 뉴스 트렌드 리포트 ===")
    lines.append(f"생성 시각: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")
    lines.append("[품질 지표]")
    lines.append(f"- 전체 뉴스 수: {metrics['total']}건")
    lines.append(f"- 요약 완료율: {metrics['summary_rate']}%")
    lines.append(f"- 카테고리 분류율: {metrics['category_rate']}%")
    lines.append(f"- 평균 본문 길이: {metrics['avg_content_len']}자")
    lines.append("")
    lines.append("[TOP 키워드]")
    for word, cnt in top_keywords:
        lines.append(f"- {word}: {cnt}회")
    lines.append("")

    if insight:
        lines.append("[AI 인사이트 - 주요 트렌드]")
        for t in insight.get("trends", []):
            lines.append(f"- {t}")
        lines.append("")
        lines.append("[AI 인사이트 - 핵심 키워드]")
        lines.append(", ".join(insight.get("keywords", [])))
        lines.append("")
        lines.append("[AI 인사이트 - 공통점]")
        lines.append(insight.get("common", "없음"))
        lines.append("")
        lines.append("[AI 인사이트 - 차이점]")
        lines.append(insight.get("difference", "없음"))
        lines.append("")
        lines.append("[AI 인사이트 - 시사점]")
        lines.append(insight.get("implications", ""))

    return "\n".join(lines)


def save_report(text: str, fmt: str = "txt", out_dir: str = "reports") -> str:
    ext = "md" if fmt == "md" else "txt"
    path = f"{out_dir}/report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{ext}"
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    logger.info(f"리포트 파일 저장: {path}")
    return path