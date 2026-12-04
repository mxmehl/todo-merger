"""Tests for closing private tasks."""

import pytest
from flask import Flask

from todo_merger import _cache, _views
from todo_merger._types import IssueItem
from todo_merger.main import main as main_blueprint

CFG = {"instance": "gh-priv", "repo": "me/todos"}


def _issue(**kwargs: object) -> IssueItem:
    defaults = {"uid": "github-1", "instance": "gh-priv", "ref": "me/todos#7", "pull": False}
    return IssueItem(**(defaults | kwargs))  # ty: ignore[invalid-argument-type]


def test_private_task_match() -> None:
    assert _views.is_private_task(_issue(), CFG)
    # Repo names are compared case-insensitively
    assert _views.is_private_task(_issue(ref="Me/Todos#7"), CFG)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"instance": "other"},
        {"pull": True},
        {"ref": "me/todos2#7"},  # repo name only starts with the private repo's name
        {"ref": "me/other#7"},
        {"ref": ""},
    ],
)
def test_not_private_task(kwargs: dict) -> None:
    assert not _views.is_private_task(_issue(**kwargs), CFG)


def test_not_private_task_without_config() -> None:
    assert not _views.is_private_task(_issue(), None)


def test_close_rejects_non_private_task() -> None:
    app = Flask(__name__)
    app.config["private_tasks_repo"] = CFG | {"service": "github", "login": None}
    with app.app_context(), pytest.raises(ValueError, match="not a task"):
        _views.private_tasks_repo_close_issue(_issue(instance="other"))


def test_close_route_rejects_foreign_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    closed: list[str] = []
    monkeypatch.setattr(_views, "private_tasks_repo_close_issue", lambda i: closed.append(i.uid))
    monkeypatch.setattr(_cache, "read_all_instances_cache", lambda: [_issue()])
    app = Flask(__name__)
    app.secret_key = "test"  # noqa: S105
    app.register_blueprint(main_blueprint)
    client = app.test_client()

    for headers in ({}, {"Origin": "http://evil.example"}):
        resp = client.post("/close", data={"issue": "github-1"}, headers=headers)
        assert resp.status_code == 403
    assert not closed
