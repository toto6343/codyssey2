"""OpenRouter API 클라이언트

API 키는 환경변수(OPENROUTER_API_KEY)로 관리하며 코드에 직접 작성하지 않는다.
"""
import os
import json
import time
import logging
import requests

logger = logging.getLogger("news_pipeline")


class OpenRouterError(Exception):
    pass


def _call_openrouter(config: dict, model: str, system_prompt: str, user_prompt: str) -> str:
    """OpenRouter chat completion 호출. 실패 시 재시도 후 예외 발생."""
    or_cfg = config["openrouter"]
    api_key = os.environ.get(or_cfg["api_key_env"])
    if not api_key:
        raise OpenRouterError(
            f"환경변수 {or_cfg['api_key_env']}가 설정되지 않았습니다. "
            f"export {or_cfg['api_key_env']}=sk-or-... 로 설정하세요."
        )

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }

    timeout = or_cfg.get("timeout_seconds", 30)
    max_retries = or_cfg.get("max_retries", 2)

    last_error = None
    for attempt in range(1, max_retries + 2):
        try:
            resp = requests.post(
                or_cfg["base_url"], headers=headers, json=payload, timeout=timeout
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()
        except requests.exceptions.Timeout:
            last_error = "타임아웃"
        except requests.exceptions.RequestException as e:
            last_error = str(e)
        except (KeyError, IndexError, json.JSONDecodeError) as e:
            last_error = f"응답 파싱 실패: {e}"

        logger.warning(f"OpenRouter 호출 실패 (시도 {attempt}/{max_retries + 1}): {last_error}")
        if attempt <= max_retries:
            time.sleep(1.5 * attempt)

    raise OpenRouterError(f"OpenRouter 호출 최종 실패: {last_error}")


def summarize_text(config: dict, title: str, content: str) -> str:
    system = (
        "너는 한국어 뉴스 요약 전문가야. "
        "기사에 명시된 사실만 사용하고 추측하거나 새로운 정보를 추가하지 마. "
        "핵심 사건, 주요 인물·기업·기관, 중요한 수치·날짜·금액을 우선적으로 보존해. "
        "불필요한 수식어와 반복 표현은 제거하고 반드시 자연스러운 한국어 2문장으로 요약해."
    )

    user = f"""다음 뉴스를 요약해줘.

제목:
{title}

본문:
{content}

요약 규칙:
1. 반드시 2문장으로 작성
2. 기사에 없는 내용은 추가하지 않기
3. 핵심 인물·기업·기관명이 있으면 유지
4. 중요한 숫자, 날짜, 금액이 있으면 가능한 한 유지
5. 개인적인 평가나 과도한 해석은 넣지 않기
6. 불필요한 서두 없이 요약문만 출력
"""

    return _call_openrouter(
        config,
        config["openrouter"]["summarize_model"],
        system,
        user
    )


def classify_category(config: dict, title: str, content: str) -> str:
    categories = config["categories"]
    cat_list = ", ".join(categories)
    system = "너는 뉴스 카테고리 분류기야. 주어진 카테고리 목록 중 정확히 하나만 골라서 그 이름만 출력해."
    user = (
        f"카테고리 목록: [{cat_list}]\n\n"
        f"제목: {title}\n본문: {content}\n\n"
        f"위 뉴스에 가장 적합한 카테고리 하나를 목록에서 골라 이름만 정확히 출력해줘."
    )
    result = _call_openrouter(config, config["openrouter"]["summarize_model"], system, user).strip()
    # 모델이 목록에 없는 답을 하면 기타 처리
    for cat in categories:
        if cat in result:
            return cat
    logger.warning(f"분류 결과가 카테고리 목록과 불일치: '{result}' -> '기타'로 처리")
    return "기타"


def analyze_sentiment(config: dict, title: str, content: str) -> str:
    system = "너는 뉴스 감성 분석기야. '긍정', '부정', '중립' 중 하나만 출력해."
    user = f"제목: {title}\n본문: {content}\n\n이 뉴스의 논조를 긍정/부정/중립 중 하나로만 답해."
    result = _call_openrouter(config, config["openrouter"]["summarize_model"], system, user).strip()
    for label in ("긍정", "부정", "중립"):
        if label in result:
            return label
    return "중립"


def analyze_insights(config: dict, news_items: list[dict]) -> dict:
    """여러 뉴스를 종합하여 트렌드/키워드/시사점 등을 분석. JSON으로 응답받아 파싱."""
    kw_cfg = config["keyword_extraction"]
    min_kw, max_kw = kw_cfg["min_keywords"], kw_cfg["max_keywords"]

    joined = "\n".join(
        f"- [{item['published_date']}] {item['title']}: {item['content'][:200]}"
        for item in news_items
    )

    system = (
        "너는 뉴스 트렌드 분석가야. 반드시 아래 JSON 형식으로만 답변하고, "
        "다른 설명이나 마크다운 코드블록 없이 순수 JSON만 출력해."
    )
    user = f"""다음은 분석 대상 뉴스 {len(news_items)}건이다:

{joined}

이 뉴스들을 종합 분석해서 아래 JSON 스키마로 답변해줘:
{{
  "trends": ["주요 트렌드 항목1", "항목2", "..."],
  "keywords": ["핵심키워드1", "핵심키워드2", "... ({min_kw}~{max_kw}개)"],
  "common_and_diff": "공통점/차이점 서술 (문자열)",
  "implications": "시사점 서술 (문자열)"
}}"""

    raw = _call_openrouter(config, config["openrouter"]["analyze_model"], system, user)

    # 코드블록으로 감싸서 응답하는 경우 대비
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        logger.error(f"인사이트 분석 JSON 파싱 실패, 원문 저장: {raw[:200]}")
        parsed = {"trends": [], "keywords": [], "common_and_diff": "", "implications": ""}

    parsed["_raw_response"] = raw
    return parsed
