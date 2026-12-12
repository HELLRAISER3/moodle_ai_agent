import logging
import sys
import colorlog
from logging.handlers import RotatingFileHandler
from pathlib import Path

def setup_logger(name: str = "app", log_file: str = "logs/app.log", level=logging.INFO) -> logging.Logger:
    if log_file:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(name)
    logger.setLevel(level)
    
    if logger.handlers:
        return logger

    log_format = "%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d - %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"

    console_handler = colorlog.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    
    color_formatter = colorlog.ColoredFormatter(
        f"%(log_color)s{log_format}",
        datefmt=date_format,
        log_colors={
            'DEBUG': 'cyan',
            'INFO': 'green',
            'WARNING': 'yellow',
            'ERROR': 'red',
            'CRITICAL': 'bold_red',
        }
    )
    console_handler.setFormatter(color_formatter)
    logger.addHandler(console_handler)

    if log_file:
        # Rotated, so a small VPS disk is not slowly filled by the log.
        file_handler = RotatingFileHandler(
            log_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding='utf-8'
        )
        file_handler.setLevel(level)
        file_formatter = logging.Formatter(log_format, datefmt=date_format)
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)

    return logger

logger = setup_logger()