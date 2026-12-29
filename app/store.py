"""单进程离线应用的 SQLite 数据。通过的审核行同时是动态帖，避免写两份正文。"""
import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path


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
        """)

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

    def record(self, author, text, result, item_id):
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
            return {"id": cur.lastrowid, "author_id": author,
                    "item_id": item_id, "created_at": stamp}

    def published(self):
        with self.lock:
            return self.db.execute("""
                SELECT text, item_id, author_id, created_at FROM audit
                WHERE item_id IS NOT NULL ORDER BY id
            """).fetchall()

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
                before=None, limit=20):
        conditions, params = [], []
        for field, value in (("author_id", author), ("label", label), ("status", status)):
            if value is not None:
                conditions.append(field + "=?")
                params.append(value)
        if published is not None:
            conditions.append("item_id IS NOT NULL" if published else "item_id IS NULL")
        if before is not None:
            conditions.append("id < ?")
            params.append(before)
        where = " AND ".join(conditions) or "1"
        with self.lock:
            rows = self.db.execute("SELECT * FROM audit WHERE " + where +
                                   " ORDER BY id DESC LIMIT ?", [*params, limit]).fetchall()
        result = []
        for row in reversed(rows):  # 保留旧接口的时间正序，取最近的一页
            entry = dict(row)
            entry["evidence_span"] = json.loads(entry.pop("span"))
            entry["published"] = entry["item_id"] is not None
            result.append(entry)
        return result

    def counts(self, author=None):
        clause = " WHERE author_id=?" if author is not None else ""
        args = (author,) if author is not None else ()
        with self.lock:
            stats = dict(self.db.execute("""
                SELECT COUNT(*) AS total, COUNT(item_id) AS published,
                       COUNT(DISTINCT author_id) AS authors,
                       COUNT(CASE WHEN status='degraded' THEN 1 END) AS degraded
                FROM audit
            """ + clause, args).fetchone())
        stats["blocked"] = stats["total"] - stats["published"] - stats["degraded"]
        return stats

    def summary(self):
        with self.lock:
            stats = self.counts()
            counts = dict(self.db.execute("SELECT label, COUNT(*) FROM audit GROUP BY label"))
            stats["labels"] = {k: counts.get(k, 0) for k in ("normal", "ad", "abuse", "privacy")}
            stats["errors"] = dict(self.db.execute(
                "SELECT error, COUNT(*) FROM audit WHERE error IS NOT NULL GROUP BY error"))
        return stats
