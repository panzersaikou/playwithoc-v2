"""SQLite revision snapshots, isolated branches and optimistic atomic commits."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import uuid

from .engine import digest
from .model import validate_story


class ConflictError(ValueError):
    pass


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, head INTEGER NOT NULL,
                    parent_project TEXT, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS revisions (
                    project_id TEXT NOT NULL, version INTEGER NOT NULL, story TEXT NOT NULL,
                    metadata TEXT NOT NULL, created_at TEXT NOT NULL,
                    PRIMARY KEY(project_id, version));
                CREATE TABLE IF NOT EXISTS plans (
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL, version INTEGER NOT NULL,
                    base_hash TEXT NOT NULL, payload TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0);
            ''')

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def create(self, story, parent=None):
        s = validate_story(story)
        pid = uuid.uuid4().hex
        now = datetime.now(timezone.utc).isoformat()
        with self.connection() as db:
            db.execute("INSERT INTO projects VALUES(?,?,?,?,?)", (pid,s["title"],1,parent,now))
            db.execute("INSERT INTO revisions VALUES(?,?,?,?,?)", (pid,1,json.dumps(s,ensure_ascii=False),
                                                                   json.dumps({"operation":"create"}),now))
        return self.get(pid)

    def get(self, pid, version=None):
        with self.connection() as db:
            p = db.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
            if p is None:
                raise KeyError("Project not found")
            version = p["head"] if version is None else version
            r = db.execute("SELECT * FROM revisions WHERE project_id=? AND version=?", (pid,version)).fetchone()
            if r is None:
                raise KeyError("Revision not found")
            return {"id":pid, "version":r["version"], "head":p["head"], "parent_project":p["parent_project"],
                    "story":validate_story(json.loads(r["story"])), "metadata":json.loads(r["metadata"])}

    def list(self):
        with self.connection() as db:
            return [dict(r) for r in db.execute("SELECT * FROM projects ORDER BY created_at DESC")]

    def history(self, pid):
        with self.connection() as db:
            return [{"version":r["version"], "metadata":json.loads(r["metadata"]), "created_at":r["created_at"]}
                    for r in db.execute("SELECT * FROM revisions WHERE project_id=? ORDER BY version DESC", (pid,))]

    def save_plan(self, pid, version, payload):
        plan_id = uuid.uuid4().hex
        with self.connection() as db:
            db.execute("INSERT INTO plans(id,project_id,version,base_hash,payload) VALUES(?,?,?,?,?)",
                       (plan_id,pid,version,payload["base_hash"],json.dumps(payload,ensure_ascii=False)))
        return {**payload, "plan_id":plan_id, "base_version":version}

    def get_plan(self, plan_id, pid):
        with self.connection() as db:
            row = db.execute("SELECT * FROM plans WHERE id=? AND project_id=?", (plan_id,pid)).fetchone()
            if row is None:
                raise KeyError("Plan not found")
            if row["used"]:
                raise ConflictError("Plan was already committed")
            return {**json.loads(row["payload"]), "base_version":row["version"], "plan_id":plan_id}

    def commit(self, pid, expected_version, story, metadata, plan_id=None):
        s = validate_story(story)
        now = datetime.now(timezone.utc).isoformat()
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT head FROM projects WHERE id=?", (pid,)).fetchone()
            if row is None:
                raise KeyError("Project not found")
            if row["head"] != expected_version:
                raise ConflictError("Workspace changed; refresh and analyze again")
            if plan_id:
                p = db.execute("SELECT * FROM plans WHERE id=? AND project_id=?", (plan_id,pid)).fetchone()
                old = db.execute("SELECT story FROM revisions WHERE project_id=? AND version=?",(pid,expected_version)).fetchone()
                if p is None or p["used"] or p["version"] != expected_version or p["base_hash"] != digest(validate_story(json.loads(old["story"]))):
                    raise ConflictError("Plan is stale or belongs to another revision")
                db.execute("UPDATE plans SET used=1 WHERE id=?", (plan_id,))
            version = expected_version + 1
            db.execute("INSERT INTO revisions VALUES(?,?,?,?,?)", (pid,version,json.dumps(s,ensure_ascii=False),
                                                                   json.dumps(metadata,ensure_ascii=False),now))
            db.execute("UPDATE projects SET head=?,title=? WHERE id=?", (version,s["title"],pid))
        return self.get(pid)

    def branch(self, pid, version=None):
        original = self.get(pid, version)
        story = original["story"]
        story["branch_id"] = "branch_" + uuid.uuid4().hex[:10]
        story["title"] += " · 分支"
        return self.create(story, parent=pid)

    def restore(self, pid, version, expected_version):
        story = self.get(pid, version)["story"]
        return self.commit(pid,expected_version,story,{"operation":"restore", "source_version":version})
