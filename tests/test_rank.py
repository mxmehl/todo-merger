"""Tests for the rank CLI helpers."""

import json
from pathlib import Path

import pytest

from todo_merger import _config
from todo_merger._types import IssueItem
from todo_merger._views import find_issue, set_ranking

ISSUES = [
    IssueItem(uid="github-1", ref="o/r#1", title="a"),
    IssueItem(uid="gitlab-aaa-2", ref="g/p#2", title="b"),
    IssueItem(uid="gitlab-bbb-3", ref="g/p#2", title="c"),
    IssueItem(uid="msplanner-4", ref="", title="d"),
]


def test_find_by_uid() -> None:
    assert [i.uid for i in find_issue(ISSUES, "github-1")] == ["github-1"]


def test_find_by_ref() -> None:
    assert [i.uid for i in find_issue(ISSUES, "o/r#1")] == ["github-1"]


def test_find_ambiguous_ref() -> None:
    assert len(find_issue(ISSUES, "g/p#2")) == 2


def test_find_no_match_and_empty_ref() -> None:
    assert find_issue(ISSUES, "nope") == []
    assert find_issue(ISSUES, "") == []


@pytest.fixture
def config_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(_config, "user_config_path", lambda *_a, **_k: tmp_path)
    return tmp_path / "issues-config.json"


def test_set_ranking_idempotent(config_path: Path) -> None:
    for _ in range(2):
        set_ranking("github-1", "pin", toggle=False)
        assert json.loads(config_path.read_text())["github-1"]["rank"] == -1


def test_set_ranking_normal_removes_rank(config_path: Path) -> None:
    set_ranking("github-1", "high", toggle=False)
    set_ranking("github-1", "normal", toggle=False)
    assert "rank" not in json.loads(config_path.read_text())["github-1"]


def test_set_ranking_toggle_default(config_path: Path) -> None:
    set_ranking("github-1", "high")
    set_ranking("github-1", "high")
    assert "rank" not in json.loads(config_path.read_text())["github-1"]
