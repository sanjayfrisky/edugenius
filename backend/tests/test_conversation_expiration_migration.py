from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MIGRATION = ROOT / "supabase" / "migrations" / "006_conversation_expiration.sql"
SCHEMA = ROOT / "supabase" / "migrations" / "001_chat_conversations.sql"
RECOVERY = ROOT / "supabase" / "migrations" / "007_recover_chat_schema.sql"


def test_expiration_is_strictly_older_than_seven_days_and_scoped_to_conversations():
    sql = MIGRATION.read_text(encoding="utf-8").lower()
    predicate = "updated_at < now() - interval '7 days'"
    assert predicate in sql
    cleanup = sql.split("create or replace function public.delete_expired_conversations()", 1)[1]
    cleanup = cleanup.split("$$;", 1)[0]
    assert "delete from public.conversations" in cleanup
    assert "delete from public.messages" not in cleanup
    assert "documents" not in cleanup and "study_packs" not in cleanup


def test_message_trigger_touches_activity_after_insert_and_content_updates():
    sql = MIGRATION.read_text(encoding="utf-8").lower()
    assert "after insert or update of content, provider, attachment_name on public.messages" in sql
    assert "security definer" in sql
    assert "set search_path = ''" in sql
    assert "update public.conversations" in sql


def test_cleanup_function_is_not_client_callable_and_cron_is_idempotent():
    sql = MIGRATION.read_text(encoding="utf-8").lower()
    assert "from public" in sql and "from anon" in sql and "from authenticated" in sql
    assert "cron.unschedule('delete-expired-conversations')" in sql
    assert "cron.schedule(" in sql
    assert "pg_catalog.to_regprocedure('cron.schedule(text,text,text)')" in sql


def test_existing_message_foreign_key_cascades():
    sql = SCHEMA.read_text(encoding="utf-8").lower()
    assert "references public.conversations(id) on delete cascade" in sql


def test_recovery_is_additive_idempotent_and_has_owner_rls():
    sql = RECOVERY.read_text(encoding="utf-8").lower()
    assert "create table if not exists public.conversations" in sql
    assert "create table if not exists public.messages" in sql
    assert "on delete cascade" in sql
    assert "enable row level security" in sql
    assert "auth.uid() = user_id" in sql
    assert "pg_catalog.pg_policies" in sql
    assert "drop table" not in sql and "truncate" not in sql
    assert "incompatible existing chat schema" in sql
    assert "information_schema.columns" in sql


def test_message_policies_check_both_owner_ids_and_parent_conversation():
    sql = RECOVERY.read_text(encoding="utf-8").lower()
    for policy in (
        '"users can view own messages"', '"users can insert own messages"',
        '"users can update own messages"', '"users can delete own messages"',
    ):
        body = sql.split(policy, 1)[1].split(";", 1)[0]
        assert "auth.uid() = user_id" in body
        assert "public.conversations" in body
        assert "c.user_id = auth.uid()" in body


def test_recovery_validates_cascade_and_auth_user_foreign_keys():
    sql = RECOVERY.read_text(encoding="utf-8").lower()
    assert "confdeltype = 'c'" in sql
    assert "'auth.users'::regclass" in sql
    assert "expected conversation_id foreign key" in sql
    assert "expected user_id foreign key" in sql


def test_recovery_never_drops_or_overwrites_existing_records():
    sql = RECOVERY.read_text(encoding="utf-8").lower()
    assert "create table if not exists" in sql
    assert "drop table" not in sql
    assert "truncate" not in sql
    assert "delete from" not in sql
    assert "update public.conversations" not in sql


def test_expiration_requires_recovery_schema_and_does_not_touch_other_tables():
    sql = MIGRATION.read_text(encoding="utf-8").lower()
    assert "apply 007_recover_chat_schema.sql" in sql
    cleanup = sql.split("create or replace function public.delete_expired_conversations()", 1)[1]
    cleanup = cleanup.split("$$;", 1)[0]
    assert "delete from public.conversations" in cleanup
    assert "delete from public.messages" not in cleanup
