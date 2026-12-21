-- Apply only after all backends using consume_ai_rate_limit(integer) are drained.
revoke all on function public.consume_ai_rate_limit(integer) from public, anon, authenticated;
drop function public.consume_ai_rate_limit(integer);
