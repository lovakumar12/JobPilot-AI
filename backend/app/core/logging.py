"""Audit-safe logging configuration that redacts credential-like fields."""

import logging
import re

SENSITIVE_PATTERN = re.compile(
    r"(?i)(password|secret|token|api[_-]?key|authorization)\s*[:=]\s*[^\s,;]+"
)


class SecretRedactingFilter(logging.Filter):
    """Mask accidental secret values before logs leave the application."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = SENSITIVE_PATTERN.sub(r"\1=[REDACTED]", record.msg)
        return True


def configure_logging(level: int = logging.INFO) -> None:
    """Initialize structured root logging with secret redaction."""
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    )
    handler.addFilter(SecretRedactingFilter())

    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
