"""Service helpers for verifying application and database health."""

import logging

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def check_database_connection(db: Session) -> bool:
    """Execute a lightweight query to verify PostgreSQL connectivity.

    Returns True if the database responds, False otherwise.
    Connection details and raw exceptions are never returned to callers.
    """
    try:
        db.execute(text("SELECT 1"))
        return True
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("Database health check failed: %s", type(exc).__name__)
        return False
