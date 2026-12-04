"""View functions, removing complexity from main.py."""

import logging

from flask import current_app

from ._cache import (
    get_unseen_issues,
    read_all_instances_cache,
    update_last_seen,
)
from ._config import read_issues_config, write_issues_config
from ._issues import (
    ISSUE_RANKING_TABLE,
    IssueItem,
    IssuesStats,
    apply_issue_filter,
    apply_user_issue_config,
    get_all_issues,
    get_issues_stats,
)
from ._private_tasks import (
    private_tasks_repo_close_gitea_issue,
    private_tasks_repo_close_github_issue,
    private_tasks_repo_close_gitlab_issue,
    private_tasks_repo_create_gitea_issue,
    private_tasks_repo_create_github_issue,
    private_tasks_repo_create_gitlab_issue,
    private_tasks_repo_get_gitea_labels,
    private_tasks_repo_get_github_labels,
    private_tasks_repo_get_gitlab_labels,
)


def get_issues_and_stats(
    cache: bool, issue_filter: str | None
) -> tuple[list[IssueItem], IssuesStats, dict[str, str], dict[str, str]]:
    """Functions to view all issues. Returns: list of IssueItem, a IssueStats
    object, list of new issue IDs, and a dict of degraded service names to error messages.
    """
    # Get issues (either cache or online)
    if cache:
        issues = read_all_instances_cache()
        degraded = current_app.config.get("degraded_services", {})
    else:
        # Get all issues from the services; degraded maps name → error message
        issues, degraded = get_all_issues()
        # Update last_seen timestamps using the freshly fetched issues
        update_last_seen(issues=issues)
    # Get previously unseen issues
    new_issues = get_unseen_issues(issues=issues)
    # Issues custom config (ranking)
    config = read_issues_config()
    issues = apply_user_issue_config(issues=issues, issue_config_dict=config)
    # Apply issue filter
    issues = apply_issue_filter(issues=issues, issue_filter=issue_filter)
    # Stats
    stats = get_issues_stats(issues)

    return issues, stats, new_issues, degraded


def find_issue(issues: list[IssueItem], key: str) -> list[IssueItem]:
    """Find issues by exact uid, or else by (non-empty) ref."""
    by_uid = [i for i in issues if i.uid == key]
    return by_uid or [i for i in issues if i.ref and i.ref == key]


def set_ranking(issue: str, rank: str, *, toggle: bool = True) -> None:
    """Set new ranking of individual issue inside of the issues configuration file.

    With toggle=True (web UI), setting the current rank again resets it. With toggle=False (CLI),
    the call is idempotent and "normal" removes the stored rank.
    """
    rank_int = ISSUE_RANKING_TABLE.get(rank, ISSUE_RANKING_TABLE["normal"])
    config: dict[str, dict[str, int | bool]] = read_issues_config()

    # Catch undefined issues
    if not issue:
        return

    # Create new issue entry if it does not exist
    if issue not in config:
        config[issue] = {}

    # Check if new ranking is the same as old -> reset to default
    if (toggle and config[issue].get("rank") == rank_int) or (
        not toggle and rank_int == ISSUE_RANKING_TABLE["normal"]
    ):
        logging.info("Resetting ranking for issue '%s'", issue)
        config[issue].pop("rank", None)
    # Setting new ranking value
    else:
        logging.info("Setting rank of issue '%s' to %s (%s)", issue, rank, rank_int)
        config[issue]["rank"] = rank_int

    # Update config file
    write_issues_config(issues_config=config)


def set_todolist(issue: str, state: str | bool) -> None:
    """Add or remove an issue from the personal todo list."""
    config = read_issues_config()

    # Convert state to bool if str
    if isinstance(state, str):
        state = state.lower() in ("yes", "true", "t", "1")

    # Catch undefined issues
    if not issue:
        return

    # Create new issue entry if it does not exist
    if issue not in config:
        config[issue] = {}

    if state:
        logging.info("Adding issue '%s' to the todo list", issue)
    else:
        logging.info("Removing issue '%s' from the todo list", issue)
    config[issue]["todolist"] = state

    # Update config file
    write_issues_config(issues_config=config)


def refresh_issues_cache() -> None:
    """Refresh the cache of issues."""
    current_app.config["current_cache_timer"] = None


def private_tasks_repo_get_labels() -> dict[str, str]:
    """Get all labels from the private tasks repository."""
    service, login = (
        current_app.config["private_tasks_repo"]["service"],
        current_app.config["private_tasks_repo"]["login"],
    )

    if service == "gitlab":
        return private_tasks_repo_get_gitlab_labels(gitlab=login)

    if service == "gitea":
        return private_tasks_repo_get_gitea_labels(gitea=login)

    return private_tasks_repo_get_github_labels(github=login)


def private_tasks_repo_create_issue(title: str, labels: list[str]) -> tuple[str, str]:
    """Create a new issue in the private tasks repository. Returns (web_url, uid)
    of the new issue.
    """
    service, login = (
        current_app.config["private_tasks_repo"]["service"],
        current_app.config["private_tasks_repo"]["login"],
    )

    if service == "gitlab":
        return private_tasks_repo_create_gitlab_issue(gitlab=login, title=title, labels=labels)

    if service == "gitea":
        return private_tasks_repo_create_gitea_issue(gitea=login, title=title, labels=labels)

    return private_tasks_repo_create_github_issue(github=login, title=title, labels=labels)


def is_private_task(issue: IssueItem, repo_cfg: dict | None) -> bool:
    """Whether the issue is a (non-PR) issue of the configured private tasks repo."""
    if not repo_cfg or issue.pull or not issue.ref:
        return False
    # The trailing "#" prevents matching repos whose name merely starts with the private repo's
    return issue.instance == repo_cfg.get("instance") and issue.ref.lower().startswith(
        f"{repo_cfg['repo'].lower()}#"
    )


def private_tasks_repo_close_issue(issue: IssueItem) -> None:
    """Close an issue of the private tasks repository. Raises ValueError if it is not one."""
    cfg = current_app.config["private_tasks_repo"]
    if not is_private_task(issue, cfg):
        msg = f"'{issue.uid}' is not a task of the private tasks repository"
        raise ValueError(msg)

    # Per-repo issue number, as opposed to the global id used in the uid
    number = int(issue.ref.rsplit("#", 1)[1])
    service, login = cfg["service"], cfg["login"]

    if service == "gitlab":
        private_tasks_repo_close_gitlab_issue(gitlab=login, number=number)
    elif service == "gitea":
        private_tasks_repo_close_gitea_issue(gitea=login, number=number)
    else:
        private_tasks_repo_close_github_issue(github=login, number=number)
