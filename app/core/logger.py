"""Configuração de logging centralizado para o TeleLy."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from app.core.paths import get_logs_dir

_initialized = False


def setup_logger(level: int = logging.INFO) -> logging.Logger:
    """Configura e retorna o logger principal da aplicação."""
    global _initialized
    logger = logging.getLogger("telely")

    if _initialized:
        return logger

    logger.setLevel(level)
    formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [%(name)s:%(module)s:%(lineno)d]: %(message)s"
    )

    # Handler para terminal
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # Handler para arquivo rotativo (máximo 5MB por arquivo, mantém até 3 backups)
    log_file = get_logs_dir() / "telely.log"
    file_handler = RotatingFileHandler(
        log_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    _initialized = True
    logger.info("Sistema de log do TeleLy inicializado. Gravando em %s", log_file)
    return logger
