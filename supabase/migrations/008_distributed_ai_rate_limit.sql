-- Shared per-user AI request limiter. Stores only request timestamps.
create table if not exists public.ai_rate_limit_windows (
  user_id uuid primary key references auth.users(id) on delete cascade,
  request_times timestamptz[] not null default '{}'::timestamptz[]
);

alter table public.ai_rate_limit_windows enable row level security;
revoke all on table public.ai_rate_limit_windows from public, anon, authenticated;

create or replace function public.consume_ai_rate_limit(p_limit integer)
returns table (allowed boolean, retry_after_seconds integer)
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_user_id uuid := auth.uid();
  v_now timestamptz := pg_catalog.clock_timestamp();
  v_times timestamptz[];
  v_count integer;
  v_oldest timestamptz;
begin
  if v_user_id is null then
    raise exception 'Authentication required.' using errcode = '28000';
  end if;
  if p_limit is null or p_limit < 1 or p_limit > 1000 then
    raise exception 'Rate limit must be between 1 and 1000.' using errcode = '22023';
  end if;

  insert into public.ai_rate_limit_windows as current_window (user_id, request_times)
  values (v_user_id, '{}'::timestamptz[])
  on conflict (user_id) do update
    set request_times = current_window.request_times
  returning current_window.request_times into v_times;

  select coalesce(pg_catalog.array_agg(request_time order by request_time), '{}'::timestamptz[])
    into v_times
  from pg_catalog.unnest(v_times) as request_time
  where request_time > v_now - interval '60 seconds';

  v_count := pg_catalog.cardinality(v_times);
  if v_count >= p_limit then
    select pg_catalog.min(request_time) into v_oldest
    from pg_catalog.unnest(v_times) as request_time;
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

-- Supabase migrations run under postgres; fail rather than install an
-- unexpectedly owned SECURITY DEFINER function.
do $$
begin
  if not exists (select 1 from pg_catalog.pg_roles where rolname = 'postgres' and rolsuper) then
    raise exception 'Expected trusted Supabase postgres function owner is unavailable.';
  end if;
end;
$$;
alter function public.consume_ai_rate_limit(integer) owner to postgres;
revoke all on function public.consume_ai_rate_limit(integer) from public, anon;
grant execute on function public.consume_ai_rate_limit(integer) to authenticated;
