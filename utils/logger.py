"""Logs sans secrets : toute valeur de variable sensible est masquée avant écriture."""
import logging
import os

SENSITIVE_VARS = ("OPENAI_API_KEY", "GOOGLE_SERVICE_ACCOUNT_JSON")


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        for name in SENSITIVE_VARS:
            val = os.environ.get(name, "")
            if len(val) >= 8:
                msg = msg.replace(val, "***")
        record.msg, record.args = msg, ()
        return True


def get_logger(name: str = "ici") -> logging.Logger:
    log = logging.getLogger(name)
    if not log.handlers:
        h = logging.StreamHandler()
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        h.addFilter(RedactFilter())
        log.addHandler(h)
        log.setLevel(logging.INFO)
    return log
