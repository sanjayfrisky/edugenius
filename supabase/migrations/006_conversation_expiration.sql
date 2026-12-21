-- Remove conversations after seven days without successful activity.
-- The existing messages.conversation_id foreign key cascades message deletion.

do $$
begin
  if pg_catalog.to_regclass('public.conversations') is null
     or pg_catalog.to_regclass('public.messages') is null then
    raise exception 'Chat schema is missing. Apply 007_recover_chat_schema.sql before conversation expiration.';
  end if;
end;
$$;

-- Message writes refresh activity only after the row write succeeds. The
-- trigger function is definer-owned so message RLS need not grant clients
-- broader UPDATE rights on conversations.
create or replace function public.touch_conversation_on_message_write()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  update public.conversations
  set updated_at = pg_catalog.now()
  where id = new.conversation_id;
  return new;
end;
$$;

revoke all on function public.touch_conversation_on_message_write() from public;
revoke all on function public.touch_conversation_on_message_write() from anon;
revoke all on function public.touch_conversation_on_message_write() from authenticated;

drop trigger if exists messages_touch_conversation_activity on public.messages;
create trigger messages_touch_conversation_activity
after insert or update of content, provider, attachment_name on public.messages
for each row execute function public.touch_conversation_on_message_write();

create index if not exists idx_conversations_expiration
  on public.conversations (updated_at);

create or replace function public.delete_expired_conversations()
returns integer
language plpgsql
security definer
set search_path = ''
as $$
declare
  deleted_count integer;
begin
  delete from public.conversations
  where updated_at < now() - interval '7 days';

  get diagnostics deleted_count = row_count;
  return deleted_count;
end;
$$;

revoke all on function public.delete_expired_conversations() from public;
revoke all on function public.delete_expired_conversations() from anon;
revoke all on function public.delete_expired_conversations() from authenticated;

-- Supabase-managed pg_cron is optional. If enabled, replace this job by name
-- so applying the migration again does not create duplicate schedules.
do $$
declare
  cron_schema_available boolean;
begin
  select exists (
    select 1 from pg_catalog.pg_extension e
    join pg_catalog.pg_namespace n on n.oid = e.extnamespace
    where e.extname = 'pg_cron' and n.nspname = 'cron'
  ) into cron_schema_available;

  if cron_schema_available
     and pg_catalog.to_regprocedure('cron.schedule(text,text,text)') is not null
     and pg_catalog.to_regprocedure('cron.unschedule(text)') is not null then
    perform cron.unschedule('delete-expired-conversations');
    perform cron.schedule(
      'delete-expired-conversations',
      '17 3 * * *',
      'select public.delete_expired_conversations();'
    );
  else
    raise notice 'Conversation cleanup function is installed but not scheduled. Enable Supabase Cron (pg_cron in schema cron), then schedule public.delete_expired_conversations() daily at 03:17 UTC using cron.schedule(text,text,text).';
  end if;
end;
$$;
