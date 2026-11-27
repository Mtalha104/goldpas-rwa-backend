"""Structured application logger for GoldPAS RWA backend."""

import logging
import sys


def get_logger(name: str = "goldpas") -> logging.Logger:
    """Return a configured logger instance."""
    logger = logging.getLogger(f"goldpas.{name}")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger
