"""单进程离线应用的 SQLite 数据。通过的审核行同时是动态帖，避免写两份正文。"""
import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path


# 仅允许选取固定表名。历史接口默认使用原有投稿表。
_REVIEW_TABLES = {"submission": "submissions", "preset": "preset_reviews", "all": "all_reviews"}


class Store:
    def __init__(self, path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=5)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA busy_timeout=5000;
            CREATE TABLE IF NOT EXISTS students (
                user_id TEXT PRIMARY KEY, salt BLOB NOT NULL, verifier BLOB NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit (
                id INTEGER PRIMARY KEY, author_id TEXT NOT NULL, created_at TEXT NOT NULL,
                text TEXT NOT NULL, label TEXT NOT NULL, status TEXT NOT NULL,
                confidence REAL NOT NULL, evidence TEXT NOT NULL, span TEXT,
                attempts INTEGER NOT NULL, error TEXT, item_id TEXT UNIQUE,
                CHECK ((item_id IS NOT NULL) = (label='normal' AND status='ok'))
            );
            CREATE INDEX IF NOT EXISTS audit_author ON audit(author_id, id DESC);
            CREATE TABLE IF NOT EXISTS bookmarks (
                id INTEGER PRIMARY KEY, user_id TEXT NOT NULL,
                item_id TEXT NOT NULL, UNIQUE(user_id, item_id)
            );

            CREATE TABLE IF NOT EXISTS removed_posts (
                item_id TEXT PRIMARY KEY NOT NULL, deleted_by TEXT NOT NULL, deleted_at TEXT NOT NULL
            );

            -- 原审核表保留完整送审文本。扩展信息和图片与审核行同时提交。
            CREATE TABLE IF NOT EXISTS post_details (
                audit_id INTEGER PRIMARY KEY REFERENCES audit(id),
                title TEXT, photo BLOB, thumbnail BLOB
            );
            CREATE TEMP VIEW submissions AS
                SELECT a.*, d.title,
                    CASE WHEN d.title IS NOT NULL THEN substr(a.text, length(d.title)+2) END AS body,
                    NULL AS category, CASE WHEN d.photo IS NOT NULL THEN a.id END AS image_id
                FROM audit AS a LEFT JOIN post_details AS d ON d.audit_id = a.id;

            -- 预置帖属于原始目录。临时表随连接关闭而消失，绝不参与 published() 回放。
            CREATE TEMP TABLE preset_reviews AS
                SELECT * FROM submissions WHERE 0;
            CREATE TEMP VIEW all_reviews AS
                SELECT * FROM submissions UNION ALL SELECT * FROM preset_reviews;
        """)

    def load_presets(self, reviews):
        # 负数游标将预置帖排在实际投稿之后。公开状态沿用原始目录。
        with self.lock, self.db:
            self.db.execute("DELETE FROM preset_reviews")
            self.db.executemany("""
                INSERT INTO preset_reviews
                    (id, author_id, item_id, title, body, category, text,
                     label, status, confidence, evidence, span, attempts, error)
                VALUES (:id, :author_id, :item_id, :title, :body, :category, :text,
                        :label, :status, :confidence, :evidence, :span, :attempts, :error)
            """, reviews)

    def close(self):
        with self.lock:
            self.db.close()

    def register(self, uid, salt, verifier):
        with self.lock, self.db:
            cursor = self.db.execute(
                "INSERT OR IGNORE INTO students VALUES (?,?,?)", (uid, salt, verifier))
            return cursor.rowcount == 1

    def credentials(self, uid):
        with self.lock:
            return self.db.execute("SELECT salt, verifier FROM students WHERE user_id=?",
                                   (uid,)).fetchone()

    def record(self, author, text, result, item_id, *, title=None, photo=None):
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            cur = self.db.execute("""
                INSERT INTO audit(author_id,created_at,text,label,status,confidence,
                                  evidence,span,attempts,error,item_id)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)
            """, (author, stamp, text, result["label"], result["status"], result["confidence"],
                  result["evidence"], json.dumps(result["evidence_span"]), result["attempts"],
                  result["error"], item_id))
            audit_id = cur.lastrowid
            if title or photo:
                self.db.execute(
                    "INSERT INTO post_details(audit_id,title,photo,thumbnail) VALUES (?,?,?,?)",
                    (audit_id, title, *(photo or (None, None))))
            return dict(self.db.execute("""
                SELECT id, author_id, item_id, created_at, title, body, image_id
                FROM submissions WHERE id=?
            """, (audit_id,)).fetchone())

    def photo(self, record_id, viewer, thumbnail=False):
        if not 0 < record_id < 2**63:
            return None
        column = "thumbnail" if thumbnail else "photo"
        with self.lock:
            row = self.db.execute(f"""
                SELECT d.{column} FROM post_details d JOIN audit a ON a.id=d.audit_id
                WHERE a.id=? AND (a.author_id=? OR ? OR
                    (a.item_id IS NOT NULL AND NOT EXISTS (
                        SELECT 1 FROM removed_posts WHERE item_id=a.item_id)))
            """, (record_id, viewer["user_id"], viewer["role"] == "admin")).fetchone()
            return row[0] if row else None

    def published(self):
        with self.lock:
            return self.db.execute("""
                SELECT text, item_id, author_id, created_at, title, body, image_id FROM submissions
                WHERE item_id IS NOT NULL ORDER BY id
            """).fetchall()

    def removed_ids(self):
        with self.lock:
            return {r[0] for r in self.db.execute("SELECT item_id FROM removed_posts")}

    def remove_post(self, item_id, actor):
        # 保留送审时的原文与证据，撤回公开展示和所有人的收藏。
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.lock, self.db:
            self.db.execute("INSERT INTO removed_posts VALUES (?,?,?)", (item_id, actor, stamp))
            self.db.execute("DELETE FROM bookmarks WHERE item_id=?", (item_id,))

    def bookmarks(self, uid):
        with self.lock:
            return [r[0] for r in self.db.execute(
                "SELECT item_id FROM bookmarks WHERE user_id=? ORDER BY id DESC", (uid,))]

    def set_bookmark(self, uid, item_id, saved):
        with self.lock, self.db:
            if saved:
                self.db.execute("INSERT OR IGNORE INTO bookmarks(user_id,item_id) VALUES (?,?)",
                                (uid, item_id))
            else:
                self.db.execute("DELETE FROM bookmarks WHERE user_id=? AND item_id=?", (uid, item_id))

    def history(self, *, author=None, label=None, status=None, published=None,
                before=None, limit=20, source="submission", item_id=None):
        conditions, params = [], []
        for field, value in (("author_id", author), ("item_id", item_id),
                             ("label", label), ("status", status)):
            if value is not None:
                conditions.append(field + "=?")
                params.append(value)
        if published is not None:
            conditions.append("item_id IS NOT NULL AND deleted_at IS NULL" if published else "item_id IS NULL")
        if before is not None:
            conditions.append("id < ?")
            params.append(before)
        where = " AND ".join(conditions) or "1"
        table = _REVIEW_TABLES[source]
        with self.lock:
            rows = self.db.execute(f"""
                SELECT * FROM (
                    SELECT a.*, r.deleted_at FROM {table} a LEFT JOIN removed_posts r USING(item_id)
                ) WHERE {where} ORDER BY id DESC LIMIT ?
            """, [*params, limit]).fetchall()
        result = []
        for row in reversed(rows):  # 保留旧接口的时间正序，取最近的一页
            entry = dict(row)
            if source != "submission":
                entry["source"] = "preset" if entry["id"] < 0 else "submission"
            entry["evidence_span"] = json.loads(entry.pop("span"))
            entry["published"] = entry["item_id"] is not None and entry["deleted_at"] is None
            result.append(entry)
        return result

    def counts(self, author=None, source="submission"):
        table = _REVIEW_TABLES[source]
        clause = " WHERE author_id=?" if author is not None else ""
        args = (author,) if author is not None else ()
        with self.lock:
            stats = dict(self.db.execute(f"""
                SELECT COUNT(*) AS total, COUNT(item_id) - COUNT(deleted_at) AS published,
                       COUNT(deleted_at) AS deleted, COUNT(DISTINCT author_id) AS authors,
                       COUNT(CASE WHEN id < 0 AND deleted_at IS NULL THEN 1 END) AS presets,
                       COUNT(CASE WHEN status='degraded' THEN 1 END) AS degraded,
                       COUNT(CASE WHEN status='ok' AND item_id IS NULL THEN 1 END) AS blocked
                FROM {table} LEFT JOIN removed_posts USING(item_id)
            """ + clause, args).fetchone())
        if source == "submission":
            stats.pop("presets")
        return stats

    def summary(self, source="submission"):
        table = _REVIEW_TABLES[source]
        with self.lock:
            stats = self.counts(source=source)
            counts = dict(self.db.execute(f"SELECT label, COUNT(*) FROM {table} GROUP BY label"))
            stats["labels"] = {k: counts.get(k, 0) for k in ("normal", "ad", "abuse", "privacy")}
            stats["errors"] = dict(self.db.execute(
                f"SELECT error, COUNT(*) FROM {table} WHERE error IS NOT NULL GROUP BY error"))
        return stats
