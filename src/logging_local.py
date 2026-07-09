import logging
from logging.handlers import SocketHandler


def create_logger():
    # create the logger
    LOGGER = logging.getLogger("rsa_estimator")
    LOGGER.setLevel(logging.DEBUG)  # will print everything
    # create file handler
    LOG_FILE_HANDLER = logging.FileHandler("pipeline.log", mode="a")
    LOG_FILE_HANDLER.setLevel(logging.DEBUG)
    # create console handler with a higher log level
    LOG_STREAM_HANDLER = logging.StreamHandler()
    LOG_STREAM_HANDLER.setLevel(logging.DEBUG)
    # create a socket handler for local processing
    REMOTE_HANDLER = SocketHandler("127.0.0.1", 19996)
    REMOTE_HANDLER.setLevel(logging.DEBUG)
    # create formatter and add it to the handlers
    FORMATTER = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    FORMATTER = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    LOG_FILE_HANDLER.setFormatter(FORMATTER)
    LOG_STREAM_HANDLER.setFormatter(FORMATTER)
    REMOTE_HANDLER.setFormatter(FORMATTER)
    # add the handlers to the logger
    LOGGER.addHandler(LOG_FILE_HANDLER)
    LOGGER.addHandler(LOG_STREAM_HANDLER)
    LOGGER.addHandler(REMOTE_HANDLER)

    LOGGER.info("Logging started")
