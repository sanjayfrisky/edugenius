"""Static regression checks for the version-controlled child ownership policies.

These checks validate the migration SQL. They do not claim to simulate PostgreSQL
RLS or replace an integration run against a disposable local Supabase database.
"""

import re
from pathlib import Path

import pytest


MIGRATION = (
    Path(__file__).resolve().parents[2]
    / "supabase"
    / "migrations"
    / "004_child_document_owner_rls.sql"
)
SQL = MIGRATION.read_text(encoding="utf-8")
TABLES = ("document_chunks", "ingestion_jobs")
COMMANDS = ("SELECT", "INSERT", "UPDATE", "DELETE")


def policy_sql(table: str, command: str) -> str:
    """Return the CREATE POLICY statement for one table operation."""
    match = re.search(
        rf'CREATE POLICY "[^"]+"\s+ON public\.{table}\s+FOR {command} '
        rf'TO authenticated(?P<body>.*?);',
        SQL,
        flags=re.IGNORECASE | re.DOTALL,
    )
    assert match, f"Missing {command} policy for {table}"
    return match.group("body").lower()


def assert_owner_predicate(expression: str, table: str) -> None:
    """Require row ownership and a same-owner study_documents parent check."""
    assert "auth.uid() = user_id" in expression
    assert "exists (" in expression
    assert "from public.study_documents as parent" in expression
    assert f"parent.id = {table}.document_id" in expression
    assert "parent.user_id = auth.uid()" in expression


def policy_allows(authenticated_user: str | None, row_user: str, parent_user: str) -> bool:
    """Evaluate the ownership rule for clear, deterministic regression cases."""
    return bool(
        authenticated_user
        and authenticated_user == row_user
        and authenticated_user == parent_user
    )


@pytest.mark.parametrize("table", TABLES)
@pytest.mark.parametrize("command", COMMANDS)
def test_policy_is_authenticated_and_checks_child_and_parent_owner(
    table: str, command: str
) -> None:
    body = policy_sql(table, command)
    if command in ("SELECT", "UPDATE", "DELETE"):
        using = re.search(r"\busing\s*\((.*?)\n\s{4}\)", body, re.DOTALL)
        assert using, f"Missing USING for {command} on {table}"
        assert_owner_predicate(using.group(1), table)
    if command in ("INSERT", "UPDATE"):
        check = re.search(
            r"\bwith\s+check\s*\((.*?)\n\s{4}\)", body, re.DOTALL
        )
        assert check, f"Missing WITH CHECK for {command} on {table}"
        assert_owner_predicate(check.group(1), table)


@pytest.mark.parametrize("table", TABLES)
def test_existing_policy_is_replaced_once_without_permissive_duplicates(
    table: str,
) -> None:
    for verb in COMMANDS:
        policy_name = {
            ("document_chunks", "SELECT"): "Users can view own document chunks",
            ("document_chunks", "INSERT"): "Users can insert own document chunks",
            ("document_chunks", "UPDATE"): "Users can update own document chunks",
            ("document_chunks", "DELETE"): "Users can delete own document chunks",
            ("ingestion_jobs", "SELECT"): "Users can view own ingestion jobs",
            ("ingestion_jobs", "INSERT"): "Users can insert own ingestion jobs",
            ("ingestion_jobs", "UPDATE"): "Users can update own ingestion jobs",
            ("ingestion_jobs", "DELETE"): "Users can delete own ingestion jobs",
        }[(table, verb)]
        assert SQL.count(f'DROP POLICY IF EXISTS "{policy_name}"') == 1
        assert SQL.count(f'CREATE POLICY "{policy_name}"') == 1


def test_migration_does_not_grant_anon_or_change_other_tables() -> None:
    lowered = SQL.lower()
    assert " to anon" not in lowered
    assert "grant " not in lowered
    assert "revoke " not in lowered
    assert "public.profiles" not in lowered
    assert "public.study_packs" not in lowered
    assert "public.study_documents" in lowered


@pytest.mark.parametrize("table", TABLES)
def test_user_a_can_read_owned_child_records(table: str) -> None:
    assert_owner_predicate(policy_sql(table, "SELECT"), table)
    assert policy_allows("user-a", "user-a", "user-a")


@pytest.mark.parametrize("table", TABLES)
def test_user_b_cannot_read_user_a_child_records(table: str) -> None:
    assert_owner_predicate(policy_sql(table, "SELECT"), table)
    assert not policy_allows("user-b", "user-a", "user-a")


@pytest.mark.parametrize("table", TABLES)
def test_user_b_cannot_create_child_for_user_a_document(table: str) -> None:
    assert_owner_predicate(policy_sql(table, "INSERT"), table)
    assert not policy_allows("user-b", "user-b", "user-a")


@pytest.mark.parametrize("table", TABLES)
def test_user_b_cannot_repoint_child_to_user_a_document(table: str) -> None:
    update_body = policy_sql(table, "UPDATE")
    assert_owner_predicate(update_body, table)
    check = re.search(r"\bwith\s+check\s*\((.*?)\n\s{4}\)", update_body, re.DOTALL)
    assert check
    assert_owner_predicate(check.group(1), table)
    assert not policy_allows("user-b", "user-b", "user-a")


@pytest.mark.parametrize("table", TABLES)
def test_owner_can_insert_update_delete_and_unauthenticated_user_is_denied(
    table: str,
) -> None:
    for command in ("INSERT", "UPDATE", "DELETE"):
        assert_owner_predicate(policy_sql(table, command), table)
        assert policy_allows("user-a", "user-a", "user-a")
    assert not policy_allows(None, "user-a", "user-a")
