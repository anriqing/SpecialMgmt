import hashlib
import json
import shutil
import sqlite3
from pathlib import Path

from sqlalchemy import text

from flask_app.config import BASE_DIR
from flask_app.extensions import db
from flask_app.services.accounts import create_user

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "legacy_django_schema.sql"


def _make_legacy(tmp_path, name="legacy.sqlite3"):
    path = tmp_path / name
    connection = sqlite3.connect(path)
    connection.executescript(FIXTURE.read_text(encoding="utf-8"))
    connection.commit()
    connection.close()
    return path


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _setup_media(tmp_path, create_demo=True):
    root = tmp_path / "media"
    root.mkdir(exist_ok=True)
    if create_demo:
        file_path = root / "attachments" / "2026" / "01" / "demo.png"
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(b"fake-png-bytes")
    return root


def _run(migrated_app, *args):
    runner = migrated_app.test_cli_runner()
    return runner.invoke(args=["migrate-from-django", *args])


def test_dry_run_reports_counts_media_and_hashes_without_writing_target(migrated_app, tmp_path):
    source = _make_legacy(tmp_path)
    before_hash = _sha256(source)
    media = _setup_media(tmp_path)
    report_path = tmp_path / "reports" / "dry-run.json"
    result = _run(
        migrated_app,
        "--source",
        str(source),
        "--media-root",
        str(media),
        "--dry-run",
        "--report",
        str(report_path),
    )
    assert result.exit_code == 0, result.output
    assert "演练" in result.output
    assert "旧库迁移专项" not in result.output  # summary does not dump rows
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["mode"] == "dry-run"
    assert report["ok"] is True
    assert report["tables"]["users"]["source"] == 4
    assert report["tables"]["initiatives"]["source"] == 1
    assert report["tables"]["tasks"]["source"] == 2
    assert report["tables"]["task_comments"]["source"] == 2
    assert report["tables"]["attachments"]["source"] == 2
    assert report["tables"]["activity_logs"]["source"] == 2
    assert report["tables"]["meeting_attendees"]["source"] == 2
    assert report["tables"]["task_watchers"]["source"] == 2
    assert report["orphans"] == []
    assert report["media"]["files_checked"] == 2
    assert report["media"]["files_missing"] == ["attachments/2026/01/note.txt"]
    assert report["media"]["thumbnails_checked"] == 1
    assert report["media"]["thumbnails_missing"] == [
        "attachments/thumbnails/2026/01/demo.png"
    ]
    hashes = report["password_hashes"]
    assert hashes["total"] == 4
    assert hashes["usable"] == 3
    assert hashes["unusable"] == 1
    assert hashes["algorithms"]["pbkdf2_sha256"] == 3
    with migrated_app.app_context():
        assert db.session.execute(text("SELECT COUNT(*) FROM users")).scalar() == 0
        assert db.session.execute(text("SELECT COUNT(*) FROM initiatives")).scalar() == 0
    assert _sha256(source) == before_hash


def test_execute_imports_everything_preserves_ids_hashes_m2m_and_attachments(
    migrated_app, tmp_path
):
    source = _make_legacy(tmp_path)
    before_hash = _sha256(source)
    media = _setup_media(tmp_path)
    report_path = tmp_path / "reports" / "execute.json"
    result = _run(
        migrated_app,
        "--source",
        str(source),
        "--media-root",
        str(media),
        "--execute",
        "--report",
        str(report_path),
    )
    assert result.exit_code == 0, result.output
    assert "迁移完成" in result.output
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["ok"] is True
    assert report["mode"] == "execute"
    assert report["imported"]["users"] == 4
    assert report["imported"]["tasks"] == 2
    assert report["imported"]["attachments"] == 2

    with migrated_app.app_context():
        users = {
            row[0]: row
            for row in db.session.execute(
                text(
                    "SELECT id, username, password, is_staff, is_active, is_superuser, "
                    "is_ldap, display_name, department, email FROM users ORDER BY id"
                )
            ).fetchall()
        }
        assert set(users) == {1, 2, 3, 4}
        assert users[2][1] == "owner"
        assert users[2][2] == "pbkdf2_sha256$260000$salt2$hashowner="
        assert users[1][3] == 1 and users[1][5] == 1
        assert users[4][6] == 1 and users[4][2] == "!ldap-unusable"
        assert users[4][7] == "LDAP 成员"

        initiative = db.session.execute(
            text(
                "SELECT id, name, background, is_archived, created_by_id, start_date "
                "FROM initiatives"
            )
        ).fetchone()
        assert tuple(initiative) == (
            1,
            "旧库迁移专项",
            "从 Django 旧库迁移",
            0,
            1,
            "2026-01-01",
        )
        memberships = db.session.execute(
            text("SELECT initiative_id, user_id, role FROM memberships ORDER BY id")
        ).fetchall()
        assert [tuple(row) for row in memberships] == [
            (1, 2, "owner"),
            (1, 3, "member"),
        ]
        assert db.session.execute(text("SELECT COUNT(*) FROM goals")).scalar() == 1
        meeting = db.session.execute(
            text(
                "SELECT initiative_id, title, host_id, created_by_id, conclusions "
                "FROM meetings WHERE id=1"
            )
        ).fetchone()
        assert tuple(meeting) == (1, "启动会", 2, 2, "会议结论")
        attendees = db.session.execute(
            text("SELECT meeting_id, user_id FROM meeting_attendees ORDER BY user_id")
        ).fetchall()
        assert [tuple(row) for row in attendees] == [(1, 2), (1, 3)]
        tasks = {
            row[0]: row
            for row in db.session.execute(
                text(
                    "SELECT id, initiative_id, kind, goal_id, meeting_id, progress, status, "
                    "assignee_id, completed_at FROM tasks ORDER BY id"
                )
            ).fetchall()
        }
        assert tasks[1][2:8] == ("subgoal", 1, None, 60, "in_progress", 3)
        assert tasks[2][2:8] == ("leftover", None, 1, 100, "done", 2)
        assert tasks[2][8] == "2026-01-10 09:05:00"
        watchers = db.session.execute(
            text("SELECT task_id, user_id FROM task_watchers ORDER BY user_id")
        ).fetchall()
        assert [tuple(row) for row in watchers] == [(1, 2), (1, 3)]
        reminders = db.session.execute(
            text(
                "SELECT id, offset_minutes, remind_at FROM task_reminders ORDER BY id"
            )
        ).fetchall()
        assert [tuple(row) for row in reminders] == [
            (1, 1440, None),
            (2, None, "2026-01-31 09:00:00"),
        ]
        comments = db.session.execute(
            text("SELECT id, task_id, author_id, parent_id, content FROM task_comments ORDER BY id")
        ).fetchall()
        assert [tuple(row) for row in comments] == [
            (1, 1, 2, None, "根评论"),
            (2, 1, 3, 1, "回复评论"),
        ]
        logs = db.session.execute(
            text(
                "SELECT id, entity_type, entity_id, action, changes, note FROM activity_logs ORDER BY id"
            )
        ).fetchall()
        assert logs[0][1:4] == ("task", 1, "progress_updated")
        assert json.loads(logs[0][4]) == [{"field": "进度", "old": "0%", "new": "60%"}]
        assert logs[0][5] == "迁移备注"
        attachments = {
            row[0]: row
            for row in db.session.execute(
                text(
                    "SELECT id, target_type, target_id, file, thumbnail, is_image, width, height, mime_type, uploaded_by_id FROM attachments ORDER BY id"
                )
            ).fetchall()
        }
        assert attachments[1][1:4] == ("task", 1, "attachments/2026/01/demo.png")
        assert attachments[1][4] == "attachments/thumbnails/2026/01/demo.png"
        assert attachments[1][5] == 1  # backfilled from image/png when legacy NULL
        assert attachments[1][6:9] == (640, 480, "image/png")
        assert attachments[2][1:6] == ("comment", 1, "attachments/2026/01/note.txt", "", 0)
        assert attachments[2][8] == "text/plain"
    assert _sha256(source) == before_hash

    # second execute refuses to overwrite without --replace
    result = _run(migrated_app, "--source", str(source), "--execute", "--media-root", str(media))
    assert result.exit_code != 0
    assert "拒绝重复导入" in result.output
    with migrated_app.app_context():
        assert db.session.execute(text("SELECT COUNT(*) FROM users")).scalar() == 4

    # explicit --replace re-imports without duplicating rows
    result = _run(
        migrated_app,
        "--source",
        str(source),
        "--execute",
        "--replace",
        "--media-root",
        str(media),
    )
    assert result.exit_code == 0, result.output
    assert "已清空目标库原有数据" in result.output
    with migrated_app.app_context():
        assert db.session.execute(text("SELECT COUNT(*) FROM users")).scalar() == 4
        assert db.session.execute(text("SELECT COUNT(*) FROM tasks")).scalar() == 2
        assert db.session.execute(text("SELECT COUNT(*) FROM attachments")).scalar() == 2


def test_orphan_foreign_keys_are_reported_and_execute_refuses(migrated_app, tmp_path):
    source = _make_legacy(tmp_path)
    connection = sqlite3.connect(source)
    connection.execute(
        "INSERT INTO initiatives_membership (id, initiative_id, user_id, role, created_at) "
        "VALUES (9, 999, 888, 'member', '2026-01-05 09:05:00')"
    )
    connection.commit()
    connection.close()
    report_path = tmp_path / "orphan-report.json"
    result = _run(
        migrated_app,
        "--source",
        str(source),
        "--dry-run",
        "--media-root",
        str(_setup_media(tmp_path)),
        "--report",
        str(report_path),
    )
    assert result.exit_code != 0
    assert "外键孤儿" in result.output
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["ok"] is False
    fields = {(item["field"], item["value"]) for item in report["orphans"]}
    assert ("initiative_id", 999) in fields
    assert ("user_id", 888) in fields

    result = _run(
        migrated_app,
        "--source",
        str(source),
        "--execute",
        "--media-root",
        str(_setup_media(tmp_path)),
    )
    assert result.exit_code != 0
    with migrated_app.app_context():
        assert db.session.execute(text("SELECT COUNT(*) FROM users")).scalar() == 0


def test_execute_failure_rolls_back_and_preserves_existing_target_data(
    migrated_app, tmp_path
):
    source = _make_legacy(tmp_path)
    connection = sqlite3.connect(source)
    # duplicate membership violates target unique constraint during import
    connection.execute(
        "INSERT INTO initiatives_membership (id, initiative_id, user_id, role, created_at) "
        "VALUES (3, 1, 2, 'member', '2026-01-05 09:04:00')"
    )
    connection.commit()
    connection.close()
    with migrated_app.app_context():
        create_user("keep_user", password="x", email="keep@example.com")
    report_path = tmp_path / "rollback-report.json"
    result = _run(
        migrated_app,
        "--source",
        str(source),
        "--execute",
        "--replace",
        "--media-root",
        str(_setup_media(tmp_path)),
        "--report",
        str(report_path),
    )
    assert result.exit_code != 0
    assert "回滚" in result.output
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["ok"] is False
    assert any("回滚" in failure["error"] for failure in report["failures"])
    with migrated_app.app_context():
        usernames = [
            row[0] for row in db.session.execute(text("SELECT username FROM users")).fetchall()
        ]
        assert usernames == ["keep_user"]
        assert db.session.execute(text("SELECT COUNT(*) FROM initiatives")).scalar() == 0
