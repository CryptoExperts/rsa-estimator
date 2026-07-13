import logging
from logging.handlers import SocketHandler
from pathlib import Path


def configure_logging(
    file="pipeline.log",
    append=True,
    level=logging.DEBUG,
    console=True,
    socket=False,
    socket_host="127.0.0.1",
    socket_port=19996,
):
    logger = logging.getLogger("rsa_estimator")
    logger.setLevel(level)

    logger.handlers.clear()

    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    logfile = Path(file)
    logfile.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if append else "w"

    file_handler = logging.FileHandler(logfile, mode=mode)
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    if console:
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(level)
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)

    if socket:
        remote_handler = SocketHandler(socket_host, socket_port)
        remote_handler.setLevel(logging.INFO)
        remote_handler.setFormatter(formatter)
        logger.addHandler(remote_handler)

    logger.info("Logging started")
    return logger
