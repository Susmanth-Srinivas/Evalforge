import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class ApiKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    requests_per_minute: Mapped[int]
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RequestLog(Base):
    __tablename__ = "request_logs"
    # The rate limit counts one key's recent rows on every request.
    __table_args__ = (Index("ix_request_logs_key_created", "api_key_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    api_key_id: Mapped[int] = mapped_column(ForeignKey("api_keys.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    requested_model: Mapped[str] = mapped_column(Text)

    # Filled in when the request finishes. A null status_code means still running or crashed.
    status_code: Mapped[int | None]
    # The request after PII redaction. Null if it was rejected before the guardrails ran.
    request_body: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    response_body: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    error: Mapped[str | None] = mapped_column(Text)
    provider_model: Mapped[str | None] = mapped_column(Text)
    # One entry per provider tried, so a fallback is visible in the log.
    attempts: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB(none_as_null=True))
    # Injection scores, PII counts and the time the checks took.
    guardrails: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    latency_ms: Mapped[int | None]
    prompt_tokens: Mapped[int | None]
    completion_tokens: Mapped[int | None]
    # Null means the price is unknown. Zero means the call was free, such as Ollama.
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 8))
