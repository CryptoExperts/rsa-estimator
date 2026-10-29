"""Application logging and isolated logging sessions for computation steps."""

import copy
import inspect
import logging
import os
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from functools import wraps
from logging.handlers import SocketHandler
from pathlib import Path
from time import perf_counter
from uuid import uuid4

FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOGGER_NAMES = ("rsa_estimator", "baseline")
_CADO_LOG_WORKDIR: ContextVar[Path | None] = ContextVar(
    "cado_log_workdir", default=None
)


def get_cado_log_directories() -> tuple[Path, Path]:
    """Return the stdout and stderr directories for CADO commands."""
    workdir = _CADO_LOG_WORKDIR.get() or Path.cwd()
    return workdir / "logs_cado_stdout", workdir / "logs_cado_stderr"


class ConsoleFormatter(logging.Formatter):
    COLORS = {
        logging.DEBUG: "\033[90m",
        logging.INFO: "\033[36m",
        logging.WARNING: "\033[33m",
        logging.ERROR: "\033[31m",
        logging.CRITICAL: "\033[1;31m",
    }

    def __init__(self, color=False):
        super().__init__(FORMAT)
        self.color = color

    def format(self, record):
        if self.color:
            record = copy.copy(record)
            color = self.COLORS.get(record.levelno, "")
            if color:
                record.levelname = f"{color}{record.levelname}\033[0m"
        return super().format(record)


def _level(value):
    if isinstance(value, int):
        return value
    result = logging.getLevelNamesMapping().get(str(value).upper())
    if result is None:
        raise ValueError(f"Invalid logging level: {value}")
    return result


def configure_logging(
    file="pipeline.log",
    append=True,
    level=logging.DEBUG,
    console=True,
    socket=False,
    socket_host="127.0.0.1",
    socket_port=19996,
    *,
    console_level=None,
    file_level=None,
    color=None,
):
    """Configure application namespaces without changing third-party loggers.

    Existing callers retain their level default; step sessions set separate
    console and file thresholds. Only handlers owned here are closed.
    """
    file_level = _level(level if file_level is None else file_level)
    console_level = _level(level if console_level is None else console_level)
    logfile = Path(file)
    logfile.parent.mkdir(parents=True, exist_ok=True)
    handlers = []
    file_handler = logging.FileHandler(
        logfile, mode="a" if append else "w", encoding="utf-8"
    )
    file_handler.setLevel(file_level)
    file_handler.setFormatter(logging.Formatter(FORMAT))
    handlers.append(file_handler)
    if console:
        stream_handler = logging.StreamHandler()
        if color is None:
            color = getattr(stream_handler.stream, "isatty", lambda: False)()
        color = color and "NO_COLOR" not in os.environ
        stream_handler.setLevel(console_level)
        stream_handler.setFormatter(ConsoleFormatter(color))
        handlers.append(stream_handler)
    if socket:
        remote_handler = SocketHandler(socket_host, socket_port)
        remote_handler.setLevel(logging.INFO)
        remote_handler.setFormatter(logging.Formatter(FORMAT))
        handlers.append(remote_handler)

    old_handlers = set()
    for name in LOGGER_NAMES:
        logger = logging.getLogger(name)
        old_handlers.update(logger.handlers)
        logger.handlers = list(handlers)
        logger.setLevel(min(handler.level for handler in handlers))
        logger.propagate = False
    for handler in old_handlers:
        if getattr(handler, "_rsa_estimator_owned", False):
            handler.close()
    for handler in handlers:
        handler._rsa_estimator_owned = True
    logger = logging.getLogger("rsa_estimator")
    logger.info("Logging started")
    return logger


def logged_step(step, *, baseline=False):
    """Wrap a runner with a unique log and restore its caller's logging state."""

    def decorate(function):
        signature = inspect.signature(function)

        @wraps(function)
        def run(*args, **kwargs):
            arguments = signature.bind(*args, **kwargs).arguments
            num_digits = arguments.get("num_digits")
            if num_digits is None:
                num_digits = int(sys.argv[1])
            candidate_workdir = arguments.get("candidate_workdir")
            if candidate_workdir is not None:
                workdir = Path(candidate_workdir)
            else:
                root = next(
                    (
                        arguments[key]
                        for key in (
                            "path_workdir_root_override",
                            "path_workdir_root",
                            "path_workdir",
                        )
                        if arguments.get(key) is not None
                    ),
                    None,
                )
                if root is None:
                    try:
                        root = os.environ["PATH_WORKDIR"]
                    except KeyError:
                        raise OSError(
                            "Environment Variable PATH_WORKDIR is not set"
                        ) from None
                suffix = "_baseline" if baseline else ""
                workdir = Path(root) / f"{num_digits}{suffix}"
            timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
            logfile = workdir / "logs" / f"{step}_{timestamp}_{uuid4().hex}.log"
            cado_log_token = _CADO_LOG_WORKDIR.set(logfile.parent.parent)
            states = []
            for name in LOGGER_NAMES:
                logger = logging.getLogger(name)
                states.append(
                    (logger, logger.handlers[:], logger.level, logger.propagate)
                )
                logger.handlers = []
            started = perf_counter()
            try:
                logger = configure_logging(
                    file=logfile,
                    append=False,
                    socket=True,
                    console_level=os.environ.get("RSA_ESTIMATOR_CONSOLE_LEVEL", "INFO"),
                    file_level=os.environ.get("RSA_ESTIMATOR_FILE_LEVEL", "DEBUG"),
                )
                logger.info(
                    "Starting %s for NUM_DIGITS=%s; log: %s", step, num_digits, logfile
                )
                try:
                    result = function(*args, **kwargs)
                except SystemExit as exc:
                    if exc.code is None or exc.code == 0:
                        logger.info(
                            "Completed %s in %.3f seconds",
                            step,
                            perf_counter() - started,
                        )
                    else:
                        logger.exception(
                            "Failed %s after %.3f seconds (exit %s)",
                            step,
                            perf_counter() - started,
                            exc.code,
                        )
                    raise
                except BaseException:
                    logger.exception(
                        "Failed %s after %.3f seconds", step, perf_counter() - started
                    )
                    raise
                logger.info(
                    "Completed %s in %.3f seconds", step, perf_counter() - started
                )
                return result
            finally:
                _CADO_LOG_WORKDIR.reset(cado_log_token)
                session_handlers = set()
                for logger, handlers, level, propagate in states:
                    session_handlers.update(logger.handlers)
                    logger.handlers = handlers
                    logger.setLevel(level)
                    logger.propagate = propagate
                for handler in session_handlers:
                    handler.close()

        return run

    return decorate
