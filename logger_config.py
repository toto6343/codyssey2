"""로깅 설정 모듈 - INFO/WARNING/ERROR 레벨을 콘솔 + 파일에 동시 기록"""
import logging
import os


def setup_logger(config: dict) -> logging.Logger:
    log_cfg = config.get("logging", {})
    log_level = getattr(logging, log_cfg.get("level", "INFO").upper(), logging.INFO)
    log_file = log_cfg.get("file", "logs/pipeline.log")

    os.makedirs(os.path.dirname(log_file), exist_ok=True)

    logger = logging.getLogger("news_pipeline")
    logger.setLevel(log_level)
    logger.propagate = False

    if logger.handlers:
        return logger  # 이미 설정된 경우 중복 핸들러 방지

    formatter = logging.Formatter(
        fmt="[%(levelname)s] %(asctime)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.setLevel(log_level)

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    file_handler.setLevel(log_level)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    return logger
