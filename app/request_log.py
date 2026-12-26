import math
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import SessionLocal
from app.errors import GatewayError
from app.models import ApiKey, RequestLog

WINDOW = timedelta(seconds=60)


async def seconds_until_allowed(session: AsyncSession, api_key: ApiKey) -> int:
    """Return 0 if the key is under its limit, otherwise how long to wait."""
    # Rejected requests do not count, or a client that keeps retrying would stay blocked.
    was_accepted = or_(RequestLog.status_code.is_(None), RequestLog.status_code != 429)
    recent = (
        select(RequestLog.created_at)
        .where(
            RequestLog.api_key_id == api_key.id,
            RequestLog.created_at > func.now() - WINDOW,
            was_accepted,
        )
        .order_by(RequestLog.created_at.desc())
        .limit(api_key.requests_per_minute)
        .subquery()
    )
    count, oldest, now = (
        await session.execute(
            select(func.count(), func.min(recent.c.created_at), func.now()).select_from(recent)
        )
    ).one()
    if count < api_key.requests_per_minute:
        return 0
    return max(1, math.ceil((oldest + WINDOW - now).total_seconds()))


async def start_request(api_key: ApiKey, model: str) -> uuid.UUID:
    """Check the rate limit and create the log row in one transaction.

    The prompt is not saved yet, because it has not been through PII redaction.
    """
    log = RequestLog(api_key_id=api_key.id, requested_model=model)
    async with SessionLocal.begin() as session:
        # Locking the key's row makes parallel requests take turns here. Without it, two
        # requests could both read "one slot left" and both get in.
        await session.execute(select(ApiKey.id).where(ApiKey.id == api_key.id).with_for_update())
        wait_seconds = await seconds_until_allowed(session, api_key)
        if wait_seconds:
            log.status_code = 429
            log.error = "Rate limit exceeded"
        session.add(log)

    if wait_seconds:
        raise GatewayError(
            429,
            f"Rate limit of {api_key.requests_per_minute} requests per minute exceeded.",
            "rate_limit_error",
            headers={"Retry-After": str(wait_seconds), "X-Request-ID": str(log.id)},
        )
    return log.id


async def finish_request(log_id: uuid.UUID, **values: Any) -> None:
    async with SessionLocal.begin() as session:
        await session.execute(update(RequestLog).where(RequestLog.id == log_id).values(**values))
