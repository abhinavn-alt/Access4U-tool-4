"""PostgreSQL connection pool and schema bootstrap for Ramp Assembler."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Optional, Union

import asyncpg

_pool: Optional[asyncpg.Pool] = None


def _as_timestamptz(value: Union[datetime, str]) -> datetime:
    """asyncpg needs datetime for TIMESTAMPTZ binds (ISO strings are rejected)."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    raise TypeError(f"created_at must be datetime or ISO str, got {type(value)!r}")

# App-prefixed table names (matches storage APP_NAME)
APP_NAME = "ramp_assembler"
T_PLANS = f"{APP_NAME}_plans"
T_LIBRARY = f"{APP_NAME}_library"
T_MAPPINGS = f"{APP_NAME}_mappings"


def _schema_sql() -> str:
    return f"""
CREATE TABLE IF NOT EXISTS {T_PLANS} (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    source_filename TEXT,
    storage_path TEXT,
    pieces JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS {T_LIBRARY} (
    id TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    type TEXT NOT NULL,
    length_ft DOUBLE PRECISION NOT NULL,
    width_ft DOUBLE PRECISION NOT NULL DEFAULT 4.0,
    source_filename TEXT,
    glb_filename TEXT,
    step_filename TEXT,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS {T_MAPPINGS} (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    entries JSONB NOT NULL DEFAULT '[]'::jsonb,
    active BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_{APP_NAME}_plans_created_at ON {T_PLANS} (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_{APP_NAME}_mappings_active ON {T_MAPPINGS} (active) WHERE active = TRUE;
"""


def normalize_database_url(url: str) -> str:
    """Accept SQLAlchemy-style postgresql+asyncpg:// or plain postgresql://."""
    url = (url or "").strip()
    if url.startswith("postgresql+asyncpg://"):
        return "postgresql://" + url[len("postgresql+asyncpg://"):]
    if url.startswith("postgres+asyncpg://"):
        return "postgresql://" + url[len("postgres+asyncpg://"):]
    return url


def _json_dumps(value: Any) -> str:
    return json.dumps(value)


def _decode_jsonb(value: Any) -> Any:
    if isinstance(value, str):
        return json.loads(value)
    return value


def _plan_row(row: asyncpg.Record) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "source_filename": row["source_filename"],
        "storage_path": row["storage_path"],
        "pieces": _decode_jsonb(row["pieces"]) or [],
        "created_at": row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else row["created_at"],
    }


def _library_row(row: asyncpg.Record) -> dict:
    return {
        "id": row["id"],
        "description": row["description"],
        "type": row["type"],
        "length_ft": float(row["length_ft"]),
        "width_ft": float(row["width_ft"]),
        "source_filename": row["source_filename"],
        "glb_filename": row["glb_filename"],
        "step_filename": row["step_filename"],
        "created_at": row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else row["created_at"],
    }


def _mapping_row(row: asyncpg.Record) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "entries": _decode_jsonb(row["entries"]) or [],
        "active": bool(row["active"]),
        "created_at": row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else row["created_at"],
    }


async def _init_connection(conn: asyncpg.Connection) -> None:
    await conn.set_type_codec(
        "jsonb",
        encoder=_json_dumps,
        decoder=json.loads,
        schema="pg_catalog",
        format="text",
    )
    await conn.set_type_codec(
        "json",
        encoder=_json_dumps,
        decoder=json.loads,
        schema="pg_catalog",
        format="text",
    )


async def connect() -> asyncpg.Pool:
    global _pool
    if _pool is not None:
        return _pool

    database_url = normalize_database_url(os.environ.get("DATABASE_URL", ""))
    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is required "
            "(e.g. postgresql+asyncpg://user:pass@localhost:5432/your_db)"
        )

    _pool = await asyncpg.create_pool(
        database_url,
        min_size=1,
        max_size=10,
        init=_init_connection,
    )
    async with _pool.acquire() as conn:
        await conn.execute(_schema_sql())
    return _pool


async def close() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("Database pool not initialized; call connect() first")
    return _pool


# ---------------------------------------------------------------- plans
async def insert_plan(plan: dict) -> dict:
    async with pool().acquire() as conn:
        await conn.execute(
            f"""
            INSERT INTO {T_PLANS} (id, name, source_filename, storage_path, pieces, created_at)
            VALUES ($1, $2, $3, $4, $5, $6::timestamptz)
            """,
            plan["id"],
            plan["name"],
            plan.get("source_filename"),
            plan.get("storage_path"),
            plan.get("pieces") or [],
            _as_timestamptz(plan["created_at"]),
        )
    return plan


async def list_plans(limit: int = 200) -> list[dict]:
    async with pool().acquire() as conn:
        rows = await conn.fetch(
            f"SELECT * FROM {T_PLANS} ORDER BY created_at DESC LIMIT $1",
            limit,
        )
    return [_plan_row(r) for r in rows]


async def get_plan(plan_id: str) -> Optional[dict]:
    async with pool().acquire() as conn:
        row = await conn.fetchrow(f"SELECT * FROM {T_PLANS} WHERE id = $1", plan_id)
    return _plan_row(row) if row else None


async def delete_plan(plan_id: str) -> None:
    async with pool().acquire() as conn:
        await conn.execute(f"DELETE FROM {T_PLANS} WHERE id = $1", plan_id)


async def update_plan_pieces(plan_id: str, pieces: list) -> Optional[dict]:
    async with pool().acquire() as conn:
        row = await conn.fetchrow(
            f"""
            UPDATE {T_PLANS} SET pieces = $2
            WHERE id = $1
            RETURNING *
            """,
            plan_id,
            pieces,
        )
    return _plan_row(row) if row else None


async def delete_plans_by_name(name: str) -> None:
    async with pool().acquire() as conn:
        await conn.execute(f"DELETE FROM {T_PLANS} WHERE name = $1", name)


# ---------------------------------------------------------------- library
async def list_library(limit: int = 1000) -> list[dict]:
    async with pool().acquire() as conn:
        rows = await conn.fetch(
            f"SELECT * FROM {T_LIBRARY} ORDER BY created_at DESC LIMIT $1",
            limit,
        )
    return [_library_row(r) for r in rows]


async def insert_library(doc: dict) -> dict:
    async with pool().acquire() as conn:
        await conn.execute(
            f"""
            INSERT INTO {T_LIBRARY} (
                id, description, type, length_ft, width_ft,
                source_filename, glb_filename, step_filename, created_at
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9::timestamptz)
            """,
            doc["id"],
            doc["description"],
            doc["type"],
            doc["length_ft"],
            doc["width_ft"],
            doc.get("source_filename"),
            doc.get("glb_filename"),
            doc.get("step_filename"),
            _as_timestamptz(doc["created_at"]),
        )
    return doc


async def delete_library(piece_id: str) -> None:
    async with pool().acquire() as conn:
        await conn.execute(f"DELETE FROM {T_LIBRARY} WHERE id = $1", piece_id)


# ---------------------------------------------------------------- mappings
async def get_active_mapping() -> Optional[dict]:
    async with pool().acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT * FROM {T_MAPPINGS} WHERE active = TRUE ORDER BY created_at DESC LIMIT 1"
        )
    return _mapping_row(row) if row else None


async def deactivate_all_mappings() -> None:
    async with pool().acquire() as conn:
        await conn.execute(f"UPDATE {T_MAPPINGS} SET active = FALSE WHERE active = TRUE")


async def insert_mapping(doc: dict) -> dict:
    async with pool().acquire() as conn:
        await conn.execute(
            f"""
            INSERT INTO {T_MAPPINGS} (id, name, entries, active, created_at)
            VALUES ($1, $2, $3, $4, $5::timestamptz)
            """,
            doc["id"],
            doc["name"],
            doc.get("entries") or [],
            bool(doc.get("active", False)),
            _as_timestamptz(doc["created_at"]),
        )
    return doc
