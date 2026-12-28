"""Static security checks for the private Google Drive token table migration."""

from pathlib import Path


MIGRATION = (
    Path(__file__).resolve().parents[2]
    / "supabase"
    / "migrations"
    / "011_google_drive_connections.sql"
)
SQL = MIGRATION.read_text(encoding="utf-8").lower()


def test_connection_table_is_private_and_owned_by_supabase_user() -> None:
    assert "create table app_private.google_drive_connections" in SQL
    assert "user_id uuid primary key references auth.users(id) on delete cascade" in SQL
    assert "encrypted_access_token text not null" in SQL
    assert "encrypted_refresh_token text not null" in SQL
    assert "access_token_expires_at timestamptz not null" in SQL


def test_frontend_roles_have_no_table_access_and_service_role_is_explicit() -> None:
    assert "enable row level security" in SQL
    assert "revoke all on schema app_private from public, anon, authenticated" in SQL
    assert "revoke all on table app_private.google_drive_connections\n  from public, anon, authenticated" in SQL
    assert "grant usage on schema app_private to service_role" in SQL
    assert "on table app_private.google_drive_connections to service_role" in SQL
    assert "create or replace function public.get_google_drive_connection" in SQL
    assert "create or replace function public.save_google_drive_connection" in SQL
    assert "create or replace function public.delete_google_drive_connection" in SQL
    assert SQL.count("to service_role") >= 4
    assert "request.jwt.claim.role" in SQL


def test_connection_can_be_removed_when_user_disconnects() -> None:
    assert "on delete cascade" in SQL
    assert "user_id uuid primary key" in SQL
