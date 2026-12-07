from datetime import date, datetime

from activetrace_lite.database import Database
from activetrace_lite.models import BrowserSnapshot, FocusSample


def build_database(tmp_path) -> Database:
    database = Database(tmp_path / "test.db")
    database.initialize()
    return database


def test_schema_version_is_recorded(tmp_path) -> None:
    database = build_database(tmp_path)
    version = database.connection.execute("PRAGMA user_version").fetchone()[0]
    assert version == 2
    database.close()


def test_focus_sample_roundtrip(tmp_path) -> None:
    database = build_database(tmp_path)
    now = datetime.now()
    database.insert_focus_sample(
        FocusSample(
            sampled_at=now,
            app_name="Code.exe",
            window_title="main.py",
            process_id=10,
            domain=None,
            category="工作",
        )
    )
    rows = database.fetch_today_focus_samples()
    assert len(rows) == 1
    assert rows[0]["app_name"] == "Code.exe"
    assert rows[0]["category"] == "工作"
    database.close()


def test_review_note_roundtrip_and_clear(tmp_path) -> None:
    database = build_database(tmp_path)
    day = date(2026, 12, 7)
    assert database.get_review_note(day) == ""
    database.save_review_note(day, "  上午完成了接口重构  ")
    assert database.get_review_note(day) == "上午完成了接口重构"
    database.save_review_note(day, "")
    assert database.get_review_note(day) == ""
    database.close()


def test_delete_all_data_clears_notes_and_events(tmp_path) -> None:
    database = build_database(tmp_path)
    day = date(2026, 12, 7)
    database.save_review_note(day, "note")
    database.insert_browser_event(
        BrowserSnapshot(
            browser="chromium",
            domain="github.com",
            title="GitHub",
            observed_at=datetime.now(),
        )
    )
    database.delete_all_data()
    assert database.get_review_note(day) == ""
    assert database.latest_browser_event_at() is None
    database.close()


def test_latest_browser_event_at(tmp_path) -> None:
    database = build_database(tmp_path)
    assert database.latest_browser_event_at() is None
    observed = datetime(2026, 12, 7, 10, 30, 0)
    database.insert_browser_event(
        BrowserSnapshot(browser="chromium", domain="github.com", title="GitHub", observed_at=observed)
    )
    assert database.latest_browser_event_at() == observed
    database.close()
