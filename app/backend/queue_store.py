import json
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path
from typing import Any


class QueueStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    async def init(self) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                """
                create table if not exists jobs (
                    id text primary key,
                    status text not null,
                    payload text not null,
                    result text,
                    error text,
                    created_at datetime default current_timestamp,
                    updated_at datetime default current_timestamp,
                    started_at datetime,
                    finished_at datetime
                )
                """
            )
            self._ensure_column(conn, "jobs", "started_at", "datetime")
            self._ensure_column(conn, "jobs", "finished_at", "datetime")
            conn.execute(
                """
                create table if not exists asset_metadata (
                    id text primary key,
                    favorite integer not null default 0,
                    tags text not null default '[]',
                    note text not null default '',
                    deleted integer not null default 0,
                    deleted_at datetime,
                    delete_mode text not null default '',
                    file_deleted integer not null default 0,
                    original_path text not null default '',
                    trash_path text not null default '',
                    original_thumbnail_path text not null default '',
                    trash_thumbnail_path text not null default '',
                    purged integer not null default 0,
                    purged_at datetime,
                    created_at datetime default current_timestamp,
                    updated_at datetime default current_timestamp
                )
                """
            )
            for column, definition in {
                "deleted_at": "datetime",
                "delete_mode": "text not null default ''",
                "file_deleted": "integer not null default 0",
                "original_path": "text not null default ''",
                "trash_path": "text not null default ''",
                "original_thumbnail_path": "text not null default ''",
                "trash_thumbnail_path": "text not null default ''",
                "purged": "integer not null default 0",
                "purged_at": "datetime",
            }.items():
                self._ensure_column(conn, "asset_metadata", column, definition)
            conn.commit()

    def _ensure_column(self, conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
        columns = {row[1] for row in conn.execute(f"pragma table_info({table})").fetchall()}
        if column not in columns:
            conn.execute(f"alter table {table} add column {column} {definition}")

    async def recover_interrupted_running(self) -> int:
        with closing(sqlite3.connect(self.db_path)) as conn:
            cursor = conn.execute(
                """
                update jobs
                set status = 'failed',
                    error = 'Interrupted by backend restart',
                    finished_at = current_timestamp,
                    updated_at = current_timestamp
                where status = 'running'
                """
            )
            conn.commit()
            return cursor.rowcount

    async def enqueue(self, payload: dict[str, Any]) -> str:
        job_id = f"job_{uuid.uuid4().hex[:10]}"
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "insert into jobs (id, status, payload) values (?, ?, ?)",
                (job_id, "pending", json.dumps(payload)),
            )
            conn.commit()
        return job_id

    async def claim_next(self) -> tuple[str, dict[str, Any]] | None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "select * from jobs where status = 'pending' order by created_at asc limit 1"
            ).fetchone()
            if not row:
                return None
            conn.execute(
                "update jobs set status = 'running', started_at = current_timestamp, updated_at = current_timestamp where id = ?",
                (row["id"],),
            )
            conn.commit()
            return row["id"], json.loads(row["payload"])

    async def finish(self, job_id: str, result: dict[str, Any], *, status: str = "success") -> None:
        if status not in {"success", "failed", "cancelled"}:
            raise ValueError(f"Unsupported finished job status: {status}")
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "update jobs set status = ?, result = ?, finished_at = current_timestamp, updated_at = current_timestamp where id = ?",
                (status, json.dumps(result), job_id),
            )
            conn.commit()

    async def fail(self, job_id: str, error: str) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                "update jobs set status = 'failed', error = ?, finished_at = current_timestamp, updated_at = current_timestamp where id = ?",
                (error, job_id),
            )
            conn.commit()

    async def cancel(self, job_id: str) -> bool:
        with closing(sqlite3.connect(self.db_path)) as conn:
            cursor = conn.execute(
                """
                update jobs
                set status = 'cancelled', error = 'Cancelled by user', finished_at = current_timestamp, updated_at = current_timestamp
                where id = ? and status in ('pending', 'running')
                """,
                (job_id,),
            )
            conn.commit()
            return cursor.rowcount > 0

    async def get_job(self, job_id: str) -> dict[str, Any] | None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("select * from jobs where id = ?", (job_id,)).fetchone()
        return dict(row) if row else None

    async def is_cancelled(self, job_id: str) -> bool:
        job = await self.get_job(job_id)
        return bool(job and job["status"] == "cancelled")

    async def list_jobs(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
        date: str | None = None,
        since_days: int | None = None,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        offset = max(0, offset)
        filters = []
        params: list[Any] = []
        if status:
            filters.append("status = ?")
            params.append(status)
        if date:
            filters.append("date(created_at) = date(?)")
            params.append(date)
        if since_days:
            filters.append("created_at >= datetime('now', ?)")
            params.append(f"-{max(1, since_days)} days")
        where = f" where {' and '.join(filters)}" if filters else ""
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                f"select * from jobs{where} order by created_at desc limit ? offset ?",
                (*params, limit, offset),
            ).fetchall()
        return [dict(row) for row in rows]

    async def get_asset_metadata(self, asset_ids: list[str]) -> dict[str, dict[str, Any]]:
        if not asset_ids:
            return {}
        placeholders = ",".join("?" for _ in asset_ids)
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                f"select * from asset_metadata where id in ({placeholders})",
                asset_ids,
            ).fetchall()
        result = {}
        for row in rows:
            item = dict(row)
            try:
                item["tags"] = json.loads(item.get("tags") or "[]")
            except json.JSONDecodeError:
                item["tags"] = []
            item["favorite"] = bool(item.get("favorite"))
            item["deleted"] = bool(item.get("deleted"))
            item["file_deleted"] = bool(item.get("file_deleted"))
            item["purged"] = bool(item.get("purged"))
            result[item["id"]] = item
        return result

    async def update_asset_metadata(
        self,
        asset_id: str,
        *,
        favorite: bool | None = None,
        tags: list[str] | None = None,
        note: str | None = None,
        deleted: bool | None = None,
        delete_mode: str | None = None,
        file_deleted: bool | None = None,
        original_path: str | None = None,
        trash_path: str | None = None,
        original_thumbnail_path: str | None = None,
        trash_thumbnail_path: str | None = None,
        purged: bool | None = None,
    ) -> dict[str, Any]:
        current = (await self.get_asset_metadata([asset_id])).get(asset_id, {})
        next_favorite = bool(current.get("favorite", False)) if favorite is None else bool(favorite)
        next_tags = current.get("tags", []) if tags is None else [str(tag).strip() for tag in tags if str(tag).strip()]
        next_note = str(current.get("note", "")) if note is None else str(note)
        next_deleted = bool(current.get("deleted", False)) if deleted is None else bool(deleted)
        next_delete_mode = str(current.get("delete_mode", "")) if delete_mode is None else str(delete_mode)
        next_file_deleted = bool(current.get("file_deleted", False)) if file_deleted is None else bool(file_deleted)
        next_original_path = str(current.get("original_path", "")) if original_path is None else str(original_path)
        next_trash_path = str(current.get("trash_path", "")) if trash_path is None else str(trash_path)
        next_original_thumbnail_path = str(current.get("original_thumbnail_path", "")) if original_thumbnail_path is None else str(original_thumbnail_path)
        next_trash_thumbnail_path = str(current.get("trash_thumbnail_path", "")) if trash_thumbnail_path is None else str(trash_thumbnail_path)
        next_purged = bool(current.get("purged", False)) if purged is None else bool(purged)
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                """
                insert into asset_metadata (
                    id, favorite, tags, note, deleted, deleted_at, delete_mode,
                    file_deleted, original_path, trash_path, original_thumbnail_path,
                    trash_thumbnail_path, purged, purged_at, updated_at
                )
                values (
                    ?, ?, ?, ?, ?,
                    case when ? then current_timestamp else null end,
                    ?, ?, ?, ?, ?, ?, ?,
                    case when ? then current_timestamp else null end,
                    current_timestamp
                )
                on conflict(id) do update set
                    favorite = excluded.favorite,
                    tags = excluded.tags,
                    note = excluded.note,
                    deleted = excluded.deleted,
                    deleted_at = case
                        when excluded.deleted = 1 and asset_metadata.deleted = 0 then current_timestamp
                        when excluded.deleted = 0 then null
                        else asset_metadata.deleted_at
                    end,
                    delete_mode = excluded.delete_mode,
                    file_deleted = excluded.file_deleted,
                    original_path = excluded.original_path,
                    trash_path = excluded.trash_path,
                    original_thumbnail_path = excluded.original_thumbnail_path,
                    trash_thumbnail_path = excluded.trash_thumbnail_path,
                    purged = excluded.purged,
                    purged_at = case
                        when excluded.purged = 1 and asset_metadata.purged = 0 then current_timestamp
                        when excluded.purged = 0 then null
                        else asset_metadata.purged_at
                    end,
                    updated_at = current_timestamp
                """,
                (
                    asset_id,
                    int(next_favorite),
                    json.dumps(next_tags),
                    next_note,
                    int(next_deleted),
                    int(next_deleted),
                    next_delete_mode,
                    int(next_file_deleted),
                    next_original_path,
                    next_trash_path,
                    next_original_thumbnail_path,
                    next_trash_thumbnail_path,
                    int(next_purged),
                    int(next_purged),
                ),
            )
            conn.commit()
        return (await self.get_asset_metadata([asset_id])).get(asset_id, {"id": asset_id})
