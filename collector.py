"""뉴스 수집 모듈

방법 1: RSS 피드 (feedparser)
방법 2: 사이트 크롤링 (requests + BeautifulSoup)
둘 다 타임아웃/오류 처리 포함.
"""
import time
import logging
import requests
import feedparser
from bs4 import BeautifulSoup

logger = logging.getLogger("news_pipeline")


def fetch_from_rss(config: dict, limit: int = 20) -> list[dict]:
    """RSS 피드에서 뉴스 목록 수집"""
    rss_cfg = config["rss"]
    url = rss_cfg["url"]
    source_name = rss_cfg["source_name"]

    logger.info(f"RSS 수집 시작: source={source_name}, url={url}")
    results = []

    try:
        feed = feedparser.parse(url)
        if feed.bozo and not feed.entries:
            logger.error(f"RSS 파싱 실패: {feed.bozo_exception}")
            return results

        for entry in feed.entries[:limit]:
            results.append({
                "source_name": source_name,
                "fetch_method": "rss",
                "title": entry.get("title", "").strip(),
                "link": entry.get("link", "").strip(),
                "description": entry.get("description", "").strip(),
                "published_at": entry.get("published", entry.get("pubDate", "")),
            })
        logger.info(f"RSS 수집 완료: {len(results)}건")
    except Exception as e:
        logger.error(f"RSS 수집 중 오류 발생: {e}")

    return results


def fetch_from_crawl(config: dict, limit: int = 20) -> list[dict]:
    """뉴스 목록 페이지를 크롤링하여 기사 목록 수집 (요청 간 지연 적용)"""
    crawl_cfg = config["crawling"]
    if not crawl_cfg.get("enabled", False):
        logger.info("크롤링이 비활성화되어 있습니다 (config.crawling.enabled=false)")
        return []

    list_url = crawl_cfg["list_url"]
    source_name = crawl_cfg["source_name"]
    timeout = crawl_cfg.get("timeout_seconds", 10)
    delay = crawl_cfg.get("request_delay_seconds", 1.5)
    headers = {"User-Agent": crawl_cfg.get("user_agent", "NewsPipelineBot/1.0")}

    logger.info(f"크롤링 수집 시작: source={source_name}, url={list_url}")
    results = []

    try:
        resp = requests.get(list_url, headers=headers, timeout=timeout)
        resp.raise_for_status()
        time.sleep(delay)  # 과도한 요청 방지

        soup = BeautifulSoup(resp.text, "html.parser")
        # 전자신문 섹션 리스트 페이지 기사 링크 패턴: a[href*="etnews.com/2026..."]
        links = soup.select("a[href*='etnews.com/2']")

        seen = set()
        for a in links:
            href = a.get("href", "")
            title = a.get_text(strip=True)
            if not href or not title or href in seen:
                continue
            seen.add(href)
            results.append({
                "source_name": source_name,
                "fetch_method": "crawl",
                "title": title,
                "link": href,
                "description": "",
                "published_at": "",
            })
            if len(results) >= limit:
                break

        logger.info(f"크롤링 수집 완료: {len(results)}건")
    except requests.exceptions.Timeout:
        logger.error(f"크롤링 타임아웃 발생: {list_url}")
    except requests.exceptions.RequestException as e:
        logger.error(f"크롤링 요청 실패: {e}")
    except Exception as e:
        logger.error(f"크롤링 중 알 수 없는 오류: {e}")

    return results


def fetch_news(config: dict, method: str = "rss", limit: int = 20) -> list[dict]:
    """method: 'rss' | 'crawl' | 'both'"""
    if method == "rss":
        return fetch_from_rss(config, limit)
    elif method == "crawl":
        return fetch_from_crawl(config, limit)
    elif method == "both":
        return fetch_from_rss(config, limit) + fetch_from_crawl(config, limit)
    else:
        raise ValueError(f"알 수 없는 수집 방법: {method}")
