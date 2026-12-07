import json
import os

from src.core.session_store import MAX_REMEMBERED_SLIDES, SessionStore, path_key

CASE = {
    "patient_id": "PID-1",
    "family_name": "DOE",
    "sex": "F",
    "include_confidential": False,
}
SLIDE = {
    "container_identifier": "C-1",
    "specimen_identifier": "B-1",
    "stain": "PAS",
    "custom_stain": "",
    "series_description": "block 1",
}


def test_roundtrip(tmp_path):
    path = tmp_path / "session.json"
    SessionStore(path).remember(CASE, [("/data/a.svs", SLIDE)])

    store = SessionStore(path)
    assert store.case == CASE
    assert store.slides == {path_key("/data/a.svs"): SLIDE}


def test_missing_and_corrupt_files_are_ignored(tmp_path):
    path = tmp_path / "session.json"
    assert SessionStore(path).case == {}

    path.write_text("{not json", encoding="utf-8")
    store = SessionStore(path)
    assert store.case == {}
    assert store.slides == {}


def test_unknown_and_mistyped_fields_are_dropped(tmp_path):
    path = tmp_path / "session.json"
    path.write_text(
        json.dumps(
            {
                "case": {"patient_id": "PID-1", "bogus": "x", "sex": 7},
                "slides": {
                    "k": {"stain": "H&E", "bogus": "x", "container_identifier": 3},
                    "not-a-dict": 1,
                },
            }
        ),
        encoding="utf-8",
    )
    store = SessionStore(path)
    assert store.case == {"patient_id": "PID-1"}
    assert store.slides == {"k": {"stain": "H&E"}}


def test_previous_entries_survive_until_pruned(tmp_path):
    path = tmp_path / "session.json"
    store = SessionStore(path)
    store.remember(CASE, [("/data/a.svs", SLIDE)])
    store.remember(CASE, [("/data/b.svs", SLIDE)])

    reloaded = SessionStore(path)
    assert set(reloaded.slides) == {path_key("/data/a.svs"), path_key("/data/b.svs")}

    reloaded.slides = {
        f"/data/{index}.svs": {} for index in range(MAX_REMEMBERED_SLIDES + 10)
    }
    reloaded.remember(CASE, [("/data/new.svs", SLIDE)])
    assert len(reloaded.slides) == MAX_REMEMBERED_SLIDES
    assert path_key("/data/new.svs") in reloaded.slides


def test_path_key_is_absolute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert path_key("a.svs") == path_key(os.path.join(str(tmp_path), "sub", "..", "a.svs"))
