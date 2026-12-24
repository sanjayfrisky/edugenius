-- Store one server-managed Google Drive connection per EduGenius user.
-- OAuth tokens must be encrypted by the backend before they reach this table.

begin;

create schema if not exists app_private;
revoke all on schema app_private from public, anon, authenticated;

create table app_private.google_drive_connections (
  user_id uuid primary key references auth.users(id) on delete cascade,
  encrypted_access_token text not null check (length(encrypted_access_token) > 0),
  encrypted_refresh_token text not null check (length(encrypted_refresh_token) > 0),
  access_token_expires_at timestamptz not null,
  google_account_id text,
  google_account_email text,
  connected_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

alter table app_private.google_drive_connections enable row level security;
revoke all on table app_private.google_drive_connections
  from public, anon, authenticated;

-- The backend's server-only Supabase secret key maps to this privileged role.
-- Browser-facing roles receive no schema or table privileges.
grant usage on schema app_private to service_role;
grant select, insert, update, delete
  on table app_private.google_drive_connections to service_role;

comment on table app_private.google_drive_connections is
  'Backend-only encrypted Google Drive OAuth credentials, keyed by Supabase user.';

-- PostgREST does not expose app_private by default. These narrowly scoped RPCs
-- let the backend use its server key without exposing token rows to browser roles.
create or replace function public.get_google_drive_connection(p_user_id uuid)
returns table (
  user_id uuid,
  encrypted_access_token text,
  encrypted_refresh_token text,
  access_token_expires_at timestamptz,
  google_account_id text,
  google_account_email text,
  connected_at timestamptz,
  updated_at timestamptz
)
language sql
security definer
set search_path = ''
as $$
  select c.user_id, c.encrypted_access_token, c.encrypted_refresh_token,
         c.access_token_expires_at, c.google_account_id, c.google_account_email,
         c.connected_at, c.updated_at
  from app_private.google_drive_connections as c
  where c.user_id = p_user_id
    and coalesce(pg_catalog.current_setting('request.jwt.claim.role', true), '') = 'service_role';
$$;

create or replace function public.save_google_drive_connection(
  p_user_id uuid,
  p_encrypted_access_token text,
  p_encrypted_refresh_token text,
  p_access_token_expires_at timestamptz,
  p_google_account_id text default null,
  p_google_account_email text default null
)
returns void
language plpgsql
security definer
set search_path = ''
as $$
begin
  if coalesce(pg_catalog.current_setting('request.jwt.claim.role', true), '') <> 'service_role' then
    raise exception 'Service role required.' using errcode = '42501';
  end if;
  insert into app_private.google_drive_connections (
    user_id, encrypted_access_token, encrypted_refresh_token,
    access_token_expires_at, google_account_id, google_account_email
  ) values (
    p_user_id, p_encrypted_access_token, p_encrypted_refresh_token,
    p_access_token_expires_at, p_google_account_id, p_google_account_email
  )
  on conflict (user_id) do update set
    encrypted_access_token = excluded.encrypted_access_token,
    encrypted_refresh_token = excluded.encrypted_refresh_token,
    access_token_expires_at = excluded.access_token_expires_at,
    google_account_id = excluded.google_account_id,
    google_account_email = excluded.google_account_email,
    updated_at = pg_catalog.now();
end;
$$;

create or replace function public.delete_google_drive_connection(p_user_id uuid)
returns boolean
language plpgsql
security definer
set search_path = ''
as $$
declare
  deleted_count integer;
begin
  if coalesce(pg_catalog.current_setting('request.jwt.claim.role', true), '') <> 'service_role' then
    raise exception 'Service role required.' using errcode = '42501';
  end if;
  delete from app_private.google_drive_connections where user_id = p_user_id;
  get diagnostics deleted_count = row_count;
  return deleted_count > 0;
end;
$$;

alter function public.get_google_drive_connection(uuid) owner to postgres;
alter function public.save_google_drive_connection(uuid, text, text, timestamptz, text, text) owner to postgres;
alter function public.delete_google_drive_connection(uuid) owner to postgres;
revoke all on function public.get_google_drive_connection(uuid) from public, anon, authenticated;
revoke all on function public.save_google_drive_connection(uuid, text, text, timestamptz, text, text) from public, anon, authenticated;
revoke all on function public.delete_google_drive_connection(uuid) from public, anon, authenticated;
grant execute on function public.get_google_drive_connection(uuid) to service_role;
grant execute on function public.save_google_drive_connection(uuid, text, text, timestamptz, text, text) to service_role;
grant execute on function public.delete_google_drive_connection(uuid) to service_role;

commit;
