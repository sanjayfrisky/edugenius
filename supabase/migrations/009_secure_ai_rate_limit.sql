-- Replace the caller-controlled rate-limit RPC with a database-controlled
-- policy. Existing request windows are preserved.

create schema if not exists app_private;
revoke all on schema app_private from public, anon, authenticated;

create table if not exists app_private.ai_rate_limit_config (
  singleton boolean primary key default true check (singleton),
  requests_per_minute integer not null check (requests_per_minute between 1 and 1000)
);

alter table app_private.ai_rate_limit_config enable row level security;
revoke all on table app_private.ai_rate_limit_config from public, anon, authenticated;
insert into app_private.ai_rate_limit_config (singleton, requests_per_minute)
values (true, 30)
on conflict (singleton) do nothing;

-- Version 008 accepted a caller-selected limit. Keep the old signature during
-- rolling backend deployment, but ignore the argument and delegate to the
-- exact same zero-argument policy and counter.

create or replace function public.consume_ai_rate_limit()
returns table (allowed boolean, retry_after_seconds integer)
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_user_id uuid := auth.uid();
  v_now timestamptz := pg_catalog.clock_timestamp();
  v_limit integer;
  v_times timestamptz[];
  v_count integer;
  v_oldest timestamptz;
begin
  if v_user_id is null then
    raise exception 'Authentication required.' using errcode = '28000';
  end if;

  select cfg.requests_per_minute into v_limit
  from app_private.ai_rate_limit_config as cfg
  where cfg.singleton = true;
  if v_limit is null or v_limit < 1 or v_limit > 1000 then
    raise exception 'Rate-limit configuration is invalid.' using errcode = '22023';
  end if;

  insert into public.ai_rate_limit_windows as current_window (user_id, request_times)
  values (v_user_id, '{}'::timestamptz[])
  on conflict (user_id) do update
    set request_times = current_window.request_times
  returning current_window.request_times into v_times;

  select coalesce(pg_catalog.array_agg(expired.request_time order by expired.request_time), '{}'::timestamptz[])
    into v_times
  from pg_catalog.unnest(v_times) as expired(request_time)
  where expired.request_time > v_now - interval '60 seconds';

  v_count := pg_catalog.cardinality(v_times);
  if v_count >= v_limit then
    select pg_catalog.min(live.request_time) into v_oldest
    from pg_catalog.unnest(v_times) as live(request_time);
    update public.ai_rate_limit_windows
    set request_times = v_times
    where user_id = v_user_id;
    return query select false, greatest(1, ceil(extract(epoch from (v_oldest + interval '60 seconds' - v_now)))::integer);
    return;
  end if;

  v_times := pg_catalog.array_append(v_times, v_now);
  update public.ai_rate_limit_windows
  set request_times = v_times
  where user_id = v_user_id;
  return query select true, 0;
end;
$$;

do $$
begin
  if not exists (select 1 from pg_catalog.pg_roles where rolname = 'postgres' and rolsuper) then
    raise exception 'Expected trusted Supabase postgres function owner is unavailable.';
  end if;
end;
$$;

alter table app_private.ai_rate_limit_config owner to postgres;
alter table public.ai_rate_limit_windows owner to postgres;
alter function public.consume_ai_rate_limit() owner to postgres;
revoke all on function public.consume_ai_rate_limit() from public, anon;
grant execute on function public.consume_ai_rate_limit() to authenticated;

create or replace function public.consume_ai_rate_limit(p_ignored_limit integer)
returns table (allowed boolean, retry_after_seconds integer)
language sql
security definer
set search_path = ''
as $$
  select result.allowed, result.retry_after_seconds
  from public.consume_ai_rate_limit() as result;
$$;

alter function public.consume_ai_rate_limit(integer) owner to postgres;
revoke all on function public.consume_ai_rate_limit(integer) from public, anon;
grant execute on function public.consume_ai_rate_limit(integer) to authenticated;
