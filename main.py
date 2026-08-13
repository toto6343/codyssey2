#!/usr/bin/env python3
"""AI 뉴스 트렌드 및 종합 분석 리포트 - CLI 엔트리포인트

사용 예:
    python main.py fetch --method rss --limit 20
    python main.py clean
    python main.py summarize --unsummarized --limit 10
    python main.py analyze --date-from 2026-08-01 --date-to 2026-08-08
    python main.py report --format md
    python main.py export --format csv --status summarized
    python main.py list --category "생성형AI·LLM"
    python main.py show --id 3
"""
import argparse
import json
import sys

from dotenv import load_dotenv
load_dotenv()  # .env 파일이 있으면 환경변수로 로드 (없으면 조용히 무시)

import db
import collector
import cleaner
import ai_client
import reporter
import exporter
from logger_config import setup_logger


def load_config(path="config.json") -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def cmd_fetch(args, config, logger):
    logger.info(f"뉴스 수집 시작: method={args.method}, limit={args.limit}")
    raw_items = collector.fetch_news(config, method=args.method, limit=args.limit)

    success, skipped = 0, 0
    with db.get_connection(config) as conn:
        for item in raw_items:
            raw_id = db.insert_raw_news(
                conn,
                item["source_name"], item["fetch_method"],
                item["title"], item["link"], item["description"], item["published_at"],
            )
            if raw_id is None:
                skipped += 1
            else:
                success += 1

    logger.info(f"수집 완료: {success}건 성공, {skipped}건 중복 스킵")


def cmd_clean(args, config, logger):
    policy = config.get("duplicate_policy", "skip")
    with db.get_connection(config) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM raw_news")
        raw_rows = cur.fetchall()

        cleaned, skipped = 0, 0
        for raw in raw_rows:
            item = cleaner.clean_item(dict(raw))
            if item is None:
                skipped += 1
                continue
            result = db.upsert_clean_news(
                conn, raw["id"], item["title"], item["link"], item["content"],
                category=None, published_date=item["published_date"], policy=policy,
            )
            if result:
                cleaned += 1
            else:
                skipped += 1

    logger.info(f"정제 완료: {cleaned}건 처리, {skipped}건 스킵")


def cmd_summarize(args, config, logger):
    with db.get_connection(config) as conn:
        if args.id:
            cur = conn.cursor()
            cur.execute("SELECT * FROM clean_news WHERE id = ?", (args.id,))
            targets = cur.fetchall()
        elif args.all:
            targets = db.fetch_clean_news(conn, limit=args.limit)
        else:  # --unsummarized 기본값
            targets = db.fetch_clean_news(conn, status="unsummarized", limit=args.limit)

        logger.info(f"요약 대상: {len(targets)}건")
        success, failed = 0, 0
        for i, row in enumerate(targets, 1):
            try:
                summary = ai_client.summarize_text(config, row["title"], row["content"])
                db.update_summary(conn, row["id"], summary)
                logger.info(f"[{i}/{len(targets)}] ID={row['id']} 요약 완료 "
                            f"({len(row['content'])}자 → {len(summary)}자)")
                success += 1
            except ai_client.OpenRouterError as e:
                logger.error(f"[{i}/{len(targets)}] ID={row['id']} 요약 실패: {e}")
                failed += 1

    logger.info(f"요약 완료: {success}건 성공, {failed}건 실패")


def cmd_classify(args, config, logger):
    """카테고리 분류 (report/analyze 전에 실행 권장). summarize와 별도 커맨드로 제공."""
    with db.get_connection(config) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM clean_news WHERE category IS NULL LIMIT ?", (args.limit,))
        targets = cur.fetchall()

        logger.info(f"분류 대상: {len(targets)}건")
        for i, row in enumerate(targets, 1):
            try:
                category = ai_client.classify_category(config, row["title"], row["content"])
                conn.execute("UPDATE clean_news SET category=? WHERE id=?", (category, row["id"]))
                logger.info(f"[{i}/{len(targets)}] ID={row['id']} -> {category}")
            except ai_client.OpenRouterError as e:
                logger.error(f"[{i}/{len(targets)}] ID={row['id']} 분류 실패: {e}")


def cmd_sentiment(args, config, logger):
    """[보너스] 감성 분석: 뉴스 논조를 긍정/부정/중립으로 분류하고 시각화."""
    with db.get_connection(config) as conn:
        cur = conn.cursor()
        if args.all:
            cur.execute("SELECT * FROM clean_news LIMIT ?", (args.limit,))
        else:  # 기본값: 미분석 대상만
            cur.execute("SELECT * FROM clean_news WHERE sentiment IS NULL LIMIT ?", (args.limit,))
        targets = cur.fetchall()

        logger.info(f"감성 분석 대상: {len(targets)}건")
        success, failed = 0, 0
        for i, row in enumerate(targets, 1):
            try:
                sentiment = ai_client.analyze_sentiment(config, row["title"], row["content"])
                db.update_sentiment(conn, row["id"], sentiment)
                logger.info(f"[{i}/{len(targets)}] ID={row['id']} -> {sentiment}")
                success += 1
            except ai_client.OpenRouterError as e:
                logger.error(f"[{i}/{len(targets)}] ID={row['id']} 감성 분석 실패: {e}")
                failed += 1

    logger.info(f"감성 분석 완료: {success}건 성공, {failed}건 실패")

    # 보너스 요구사항: 감성 분포 시각화
    # (차트 저장 로그는 reporter.chart_sentiment_distribution() 내부에서만 남긴다.
    #  여기서 반환값을 받아 다시 로깅하면 동일 메시지가 중복 출력되므로 생략)
    with db.get_connection(config) as conn:
        rows = [dict(r) for r in db.fetch_clean_news(conn)]
    reporter.chart_sentiment_distribution(rows)


def cmd_analyze(args, config, logger):
    with db.get_connection(config) as conn:
        rows = db.fetch_clean_news(
            conn, category=args.category, date_from=args.date_from, date_to=args.date_to
        )
        news_items = [dict(r) for r in rows]

        logger.info(f"분석 대상: {len(news_items)}건")
        if not news_items:
            logger.warning("분석할 뉴스가 없습니다.")
            return

        logger.info("AI 분석 요청 중...")
        try:
            insight = ai_client.analyze_insights(config, news_items)
        except ai_client.OpenRouterError as e:
            logger.error(f"분석 실패: {e}")
            return
        logger.info("분석 완료")

        db.insert_insight(
            conn, args.date_from, args.date_to, args.category, len(news_items),
            json.dumps(insight.get("trends", []), ensure_ascii=False),
            json.dumps(insight.get("keywords", []), ensure_ascii=False),
            insight.get("common_and_diff", ""),
            insight.get("implications", ""),
            insight.get("_raw_response", ""),
        )

    print("\n=== AI 인사이트 분석 결과 ===")
    print("[주요 트렌드]")
    for t in insight.get("trends", []):
        print(f"- {t}")
    print("\n[핵심 키워드]")
    print(", ".join(insight.get("keywords", [])))
    print("\n[공통점/차이점]")
    print(insight.get("common_and_diff", ""))
    print("\n[시사점]")
    print(insight.get("implications", ""))


def cmd_report(args, config, logger):
    with db.get_connection(config) as conn:
        rows = db.fetch_clean_news(conn, date_from=args.date_from, date_to=args.date_to)
        rows = [dict(r) for r in rows]

        cur = conn.cursor()
        cur.execute("SELECT * FROM insights ORDER BY created_at DESC LIMIT 1")
        last_insight_row = cur.fetchone()

    metrics = reporter.compute_quality_metrics(rows)

    insight = None
    ai_keywords = []
    if last_insight_row:
        ai_keywords = json.loads(last_insight_row["keywords"] or "[]")
        insight = {
            "trends": json.loads(last_insight_row["trends"] or "[]"),
            "keywords": ai_keywords,
            "implications": last_insight_row["implications"] or "",
            "common_and_diff": last_insight_row["common_and_diff"] or "",
        }

    if ai_keywords:
        top_kw = reporter.top_n_from_ai_keywords(rows, ai_keywords, n=args.top_n)
        if not top_kw:  # AI 키워드가 본문에서 하나도 안 걸리면 폴백
            logger.warning("AI 키워드가 기사 본문에서 매칭되지 않아 제목 토큰화 방식으로 대체합니다.")
            top_kw = reporter.top_n_keywords(rows, n=args.top_n)
    else:
        logger.warning("저장된 AI 인사이트가 없어 제목 토큰화 방식으로 TOP 키워드를 집계합니다. "
                        "먼저 `analyze` 명령을 실행하면 더 정확한 키워드 집계가 가능합니다.")
        top_kw = reporter.top_n_keywords(rows, n=args.top_n)

    reporter.chart_category_distribution(rows)
    reporter.chart_daily_trend(rows)

    text = reporter.build_report_text(rows, metrics, top_kw, insight)
    print(text)
    path = reporter.save_report(text, fmt=args.format)
    logger.info(f"리포트 생성 완료: {path}")


def cmd_export(args, config, logger):
    with db.get_connection(config) as conn:
        rows = db.fetch_clean_news(conn, status=args.status, category=args.category)

    fn = exporter.EXPORTERS.get(args.format)
    if not fn:
        logger.error(f"지원하지 않는 포맷: {args.format}")
        return
    path = fn(rows)
    logger.info(f"내보내기 완료: {path}")


def cmd_list(args, config, logger):
    with db.get_connection(config) as conn:
        rows = db.fetch_clean_news(
            conn, category=args.category, date_from=args.date_from,
            date_to=args.date_to, limit=args.limit,
        )
    page = rows[args.offset: args.offset + args.limit] if args.offset else rows
    for r in page:
        print(f"[{r['id']}] {r['published_date']} | {r['category'] or '미분류'} | {r['title']}")
    print(f"\n총 {len(rows)}건 중 {len(page)}건 표시")


def cmd_show(args, config, logger):
    with db.get_connection(config) as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM clean_news WHERE id = ?", (args.id,))
        row = cur.fetchone()
    if not row:
        print(f"ID {args.id}에 해당하는 뉴스가 없습니다.")
        return
    print(f"제목: {row['title']}")
    print(f"링크: {row['link']}")
    print(f"카테고리: {row['category']}")
    print(f"날짜: {row['published_date']}")
    print(f"감성: {row['sentiment']}")
    print(f"요약: {row['summary']}")
    print(f"\n본문: {row['content']}")


def build_parser():
    parser = argparse.ArgumentParser(description="AI 뉴스 트렌드 파이프라인 CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_fetch = sub.add_parser("fetch", help="뉴스 수집")
    p_fetch.add_argument("--method", choices=["rss", "crawl", "both"], default="rss")
    p_fetch.add_argument("--limit", type=int, default=20)
    p_fetch.set_defaults(func=cmd_fetch)

    p_clean = sub.add_parser("clean", help="데이터 정제")
    p_clean.set_defaults(func=cmd_clean)

    p_sum = sub.add_parser("summarize", help="AI 요약")
    g = p_sum.add_mutually_exclusive_group()
    g.add_argument("--all", action="store_true")
    g.add_argument("--id", type=int)
    g.add_argument("--unsummarized", action="store_true", default=True)
    p_sum.add_argument("--limit", type=int, default=10)
    p_sum.set_defaults(func=cmd_summarize)

    p_classify = sub.add_parser("classify", help="카테고리 분류 (AI)")
    p_classify.add_argument("--limit", type=int, default=50)
    p_classify.set_defaults(func=cmd_classify)

    p_sentiment = sub.add_parser("sentiment", help="[보너스] 감성 분석 (AI)")
    p_sentiment.add_argument("--limit", type=int, default=50)
    p_sentiment.add_argument("--all", action="store_true", help="이미 분석된 것도 다시 분석")
    p_sentiment.set_defaults(func=cmd_sentiment)

    p_analyze = sub.add_parser("analyze", help="AI 인사이트 분석")
    p_analyze.add_argument("--date-from", dest="date_from")
    p_analyze.add_argument("--date-to", dest="date_to")
    p_analyze.add_argument("--category")
    p_analyze.set_defaults(func=cmd_analyze)

    p_report = sub.add_parser("report", help="리포트 생성")
    p_report.add_argument("--format", choices=["txt", "md"], default="txt")
    p_report.add_argument("--date-from", dest="date_from")
    p_report.add_argument("--date-to", dest="date_to")
    p_report.add_argument("--top-n", dest="top_n", type=int, default=10)
    p_report.set_defaults(func=cmd_report)

    p_export = sub.add_parser("export", help="데이터 내보내기")
    p_export.add_argument("--format", choices=["csv", "jsonl", "excel"], default="csv")
    p_export.add_argument("--status", choices=["summarized", "unsummarized"])
    p_export.add_argument("--category")
    p_export.set_defaults(func=cmd_export)

    p_list = sub.add_parser("list", help="[보너스] 뉴스 목록 조회")
    p_list.add_argument("--category")
    p_list.add_argument("--date-from", dest="date_from")
    p_list.add_argument("--date-to", dest="date_to")
    p_list.add_argument("--limit", type=int, default=20)
    p_list.add_argument("--offset", type=int, default=0)
    p_list.set_defaults(func=cmd_list)

    p_show = sub.add_parser("show", help="[보너스] 뉴스 상세 조회")
    p_show.add_argument("--id", type=int, required=True)
    p_show.set_defaults(func=cmd_show)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    config = load_config()
    logger = setup_logger(config)
    db.init_db(config)

    try:
        args.func(args, config, logger)
    except Exception as e:
        logger.error(f"실행 중 예외 발생: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()