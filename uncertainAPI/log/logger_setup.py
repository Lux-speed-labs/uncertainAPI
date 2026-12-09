"""Stdout loguru setup following the Port Ocean logger pattern.

Ocean removes the default sink, stamps each record with a hostname and
instance, and writes a colored stdout line. Its Port HTTP log shipper and
secret redaction filter are not part of this runtime.
"""

from __future__ import annotations

import os
import sys
import traceback
import uuid
from typing import Literal

import loguru
from loguru import logger

LogLevel = Literal["ERROR", "WARNING", "INFO", "DEBUG", "CRITICAL"]


def setup_logger(level: LogLevel = "INFO") -> None:
    """Replace loguru's default sink with the Ocean stdout handler."""

    logger.remove()
    logger.configure(
        extra={"hostname": _resolve_hostname(), "instance": str(uuid.uuid4())}
    )
    logger_format = (
        "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
        "<level>{level: <8}</level> | "
        "<level>{message}</level>"
    )
    if level == "DEBUG":
        logger_format += " | {extra}"

    logger.add(
        sys.stdout,
        level=level.upper(),
        format=logger_format,
        enqueue=True,
        diagnose=False,
    )
    logger.configure(patcher=_combined_patcher)


def _combined_patcher(record: loguru.Record) -> None:
    _extract_traceback(record)
    _exception_deserializer(record)


def _extract_traceback(record: loguru.Record) -> None:
    exception: loguru.RecordException | None = record["exception"]
    if exception is not None and exception.traceback is not None:
        record["extra"]["traceback"] = "".join(
            traceback.format_exception(
                type(exception.value) if exception.value is not None else None,
                exception.value,
                exception.traceback,
            )
        )


def _exception_deserializer(record: loguru.Record) -> None:
    """Keep exception subclasses serializable.

    Loguru cannot deserialize some Exception subclasses. Ocean replaces the
    value with a plain Exception string so the record can be shipped.
    """

    exception: loguru.RecordException | None = record["exception"]
    if exception is not None:
        fixed = Exception(str(exception.value))
        record["exception"] = exception._replace(value=fixed)

    for key, value in record["extra"].items():
        if isinstance(value, BaseException):
            record["extra"][key] = Exception(str(value))


def _resolve_hostname() -> str:
    try:
        return os.uname().nodename
    except Exception:
        return "unknown"
