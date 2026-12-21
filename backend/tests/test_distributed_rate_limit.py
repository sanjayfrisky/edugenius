from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

import pytest

from backend.core.security import AuthenticatedUser
from modules.ai_generator import (
    RateLimitBackendError,
    UserRateLimitError,
    enforce_user_rate_limit,
)


def user(uid="user-a", token="verified-token"):
    return AuthenticatedUser(user_id=uid, access_token=token)


def rpc_result(allowed, retry=0):
    response = Mock()
    response.data = [{"allowed": allowed, "retry_after_seconds": retry}]
    client = Mock()
    client.rpc.return_value.execute.return_value = response
    return client


def test_accepted_request_calls_authenticated_rpc_without_client_limit():
    with patch("backend.db.client.get_user_supabase_client", return_value=rpc_result(True)) as factory:
        enforce_user_rate_limit(user())
    factory.assert_called_once()
    factory.return_value.rpc.assert_called_once_with("consume_ai_rate_limit")


def test_rejected_request_preserves_exact_retry_after():
    with patch("backend.db.client.get_user_supabase_client", return_value=rpc_result(False, 23)):
        with pytest.raises(UserRateLimitError) as error:
            enforce_user_rate_limit(user())
    assert error.value.retry_after_seconds == 23


def test_users_are_passed_as_distinct_verified_sessions():
    with patch("backend.db.client.get_user_supabase_client", return_value=rpc_result(True)) as factory:
        enforce_user_rate_limit(user("a"))
        enforce_user_rate_limit(user("b", "other-token"))
    assert [call.args[0].user_id for call in factory.call_args_list] == ["a", "b"]


def test_missing_identity_or_session_fails_closed():
    with pytest.raises(RateLimitBackendError):
        enforce_user_rate_limit(user(token=""))
    with pytest.raises(RateLimitBackendError):
        enforce_user_rate_limit(object())


@pytest.mark.parametrize("failure", [RuntimeError("rpc error"), TimeoutError("timeout")])
def test_rpc_failure_and_timeout_fail_closed(failure):
    client = Mock()
    client.rpc.return_value.execute.side_effect = failure
    with patch("backend.db.client.get_user_supabase_client", return_value=client):
        with pytest.raises(RateLimitBackendError):
            enforce_user_rate_limit(user())


def test_failure_diagnostics_are_sanitized_and_classified():
    from modules.ai_generator.rate_limiter import _rate_limit_error_metadata

    error = RuntimeError("safe type only")
    error.code = "PGRST202"
    error.status_code = 404
    assert _rate_limit_error_metadata(error) == ("rpc_missing", "PGRST202", "404")


def test_missing_rpc_error_is_logged_without_exception_message(caplog):
    from modules.ai_generator.rate_limiter import _rate_limit_logger

    failure = RuntimeError("Bearer super-secret-token")
    failure.code = "PGRST202"
    client = Mock()
    client.rpc.return_value.execute.side_effect = failure
    with patch("backend.db.client.get_user_supabase_client", return_value=client):
        with caplog.at_level("ERROR", logger=_rate_limit_logger.name):
            with pytest.raises(RateLimitBackendError):
                enforce_user_rate_limit(user())
    assert "rpc_missing" in caplog.text
    assert "Bearer super-secret-token" not in caplog.text
    assert "super-secret-token" not in caplog.text


def test_rpc_has_no_limit_or_identity_arguments():
    client = rpc_result(True)
    with patch("backend.db.client.get_user_supabase_client", return_value=client):
        enforce_user_rate_limit(user("user-a"))
    assert client.rpc.call_args.args == ("consume_ai_rate_limit",)
    assert client.rpc.call_args.kwargs == {}


def test_concurrent_backend_calls_delegate_atomicity_to_database_rpc():
    client = rpc_result(True)
    with patch("backend.db.client.get_user_supabase_client", return_value=client):
        with ThreadPoolExecutor(max_workers=12) as pool:
            list(pool.map(lambda _: enforce_user_rate_limit(user()), range(12)))
    assert client.rpc.call_count == 12


def test_migration_contains_privilege_and_expired_window_contracts():
    from pathlib import Path

    migration = Path(__file__).resolve().parents[2] / "supabase/migrations/009_secure_ai_rate_limit.sql"
    sql = migration.read_text(encoding="utf-8").lower()
    assert "enable row level security" in sql
    assert "from public, anon, authenticated" in sql
    assert "from public, anon" in sql
    assert "to authenticated" in sql
    assert "auth.uid()" in sql
    assert "interval '60 seconds'" in sql
    assert "security definer" in sql and "set search_path = ''" in sql
    assert "values (true, 30)" in sql
    assert "create or replace function public.consume_ai_rate_limit(p_ignored_limit integer)" in sql
    assert "app_private.ai_rate_limit_config" in sql


def test_009_legacy_signature_ignores_limit_and_delegates_to_shared_rpc():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "supabase/migrations"
    sql = (root / "009_secure_ai_rate_limit.sql").read_text(encoding="utf-8").lower()
    wrapper = sql.split("create or replace function public.consume_ai_rate_limit(p_ignored_limit integer)", 1)[1]
    assert "security definer" in wrapper
    assert "set search_path = ''" in wrapper
    assert "from public.consume_ai_rate_limit()" in wrapper
    assert "p_ignored_limit" not in wrapper.split("as $$", 1)[1]
    assert "grant execute on function public.consume_ai_rate_limit(integer) to authenticated" in sql


def test_010_cleanup_removes_only_legacy_signature_after_rollout():
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "supabase/migrations/010_remove_legacy_rate_limit_rpc.sql"
    sql = path.read_text(encoding="utf-8").lower()
    assert "after all backends" in sql
    assert "drop function public.consume_ai_rate_limit(integer)" in sql
    assert "consume_ai_rate_limit()" not in sql
