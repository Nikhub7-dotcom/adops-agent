"""Logging setup with secret redaction."""
import logging
import sys

from app.config import get_settings

_configured = False


class SecretRedactingFilter(logging.Filter):
    """Replaces any known secret value found in a log message."""

    def __init__(self, secrets: list[str]) -> None:
        super().__init__()
        self._secrets = [s for s in secrets if s]

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        for secret in self._secrets:
            message = message.replace(secret, "***REDACTED***")
        record.msg = message
        record.args = ()
        return True


def setup_logging() -> None:
    """Configure root logging once. Safe to call multiple times."""
    global _configured
    if _configured:
        return

    settings = get_settings()
    secrets = [settings.groq_api_key.get_secret_value()]
    if settings.qdrant_api_key:
        secrets.append(settings.qdrant_api_key.get_secret_value())

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s", "%H:%M:%S")
    )
    handler.addFilter(SecretRedactingFilter(secrets))

    root = logging.getLogger()
    root.setLevel(settings.log_level)
    root.addHandler(handler)

    # Third-party libraries that log every HTTP call at INFO.
    for noisy in ("httpx", "httpcore", "urllib3", "sentence_transformers", "qdrant_client"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    _configured = True