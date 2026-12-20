-- Additive recovery for deployments where migration 001 was not applied.
-- Existing tables and rows are never dropped or recreated.

create table if not exists public.conversations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  title text not null default 'New Chat',
  context_text text,
  attachment_name text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.messages (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.conversations(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  role text not null check (role in ('user', 'assistant')),
  content text not null,
  provider text,
  attachment_name text,
  created_at timestamptz not null default now()
);

-- Fail closed when a pre-existing table is not compatible with the schema
-- expected by the frontend. Existing rows and objects are never rewritten.
do $$
declare
  missing_columns text;
  wrong_columns text;
  has_conversation_fk boolean;
  has_user_fk boolean;
  has_role_check boolean;
begin
  select pg_catalog.string_agg(required.name, ', ' order by required.name)
    into missing_columns
  from (values
    ('conversations', 'id', 'uuid'), ('conversations', 'user_id', 'uuid'),
    ('conversations', 'title', 'text'), ('conversations', 'context_text', 'text'),
    ('conversations', 'attachment_name', 'text'), ('conversations', 'created_at', 'timestamp with time zone'),
    ('conversations', 'updated_at', 'timestamp with time zone'),
    ('messages', 'id', 'uuid'), ('messages', 'conversation_id', 'uuid'),
    ('messages', 'user_id', 'uuid'), ('messages', 'role', 'text'),
    ('messages', 'content', 'text'), ('messages', 'provider', 'text'),
    ('messages', 'attachment_name', 'text'), ('messages', 'created_at', 'timestamp with time zone')
  ) as required(table_name, name, data_type)
  where pg_catalog.to_regclass('public.' || required.table_name) is not null
    and not exists (
      select 1 from information_schema.columns c
      where c.table_schema = 'public' and c.table_name = required.table_name
        and c.column_name = required.name
    );

  select pg_catalog.string_agg(required.table_name || '.' || required.name || ' expected ' || required.data_type || ', found ' || c.data_type, '; ' order by required.table_name, required.name)
    into wrong_columns
  from (values
    ('conversations', 'id', 'uuid'), ('conversations', 'user_id', 'uuid'),
    ('conversations', 'title', 'text'), ('conversations', 'context_text', 'text'),
    ('conversations', 'attachment_name', 'text'), ('conversations', 'created_at', 'timestamp with time zone'),
    ('conversations', 'updated_at', 'timestamp with time zone'),
    ('messages', 'id', 'uuid'), ('messages', 'conversation_id', 'uuid'),
    ('messages', 'user_id', 'uuid'), ('messages', 'role', 'text'),
    ('messages', 'content', 'text'), ('messages', 'provider', 'text'),
    ('messages', 'attachment_name', 'text'), ('messages', 'created_at', 'timestamp with time zone')
  ) as required(table_name, name, data_type)
  join information_schema.columns c
    on c.table_schema = 'public' and c.table_name = required.table_name and c.column_name = required.name
  where pg_catalog.to_regclass('public.' || required.table_name) is not null
    and c.data_type <> required.data_type;

  if missing_columns is not null or wrong_columns is not null then
    raise exception 'Incompatible existing chat schema. Missing columns: %. Incompatible types: %. No existing data was changed.',
      coalesce(missing_columns, 'none'), coalesce(wrong_columns, 'none');
  end if;

  select exists (
    select 1 from pg_catalog.pg_constraint con
    join pg_catalog.pg_class rel on rel.oid = con.conrelid
    join pg_catalog.pg_namespace ns on ns.oid = rel.relnamespace
    where ns.nspname = 'public' and rel.relname = 'messages' and con.contype = 'f'
      and con.confrelid = 'public.conversations'::regclass and con.confdeltype = 'c'
      and con.conkey = array[(select attnum from pg_catalog.pg_attribute where attrelid = rel.oid and attname = 'conversation_id')]
  ) into has_conversation_fk;
  if not has_conversation_fk then
    raise exception 'Incompatible public.messages schema: expected conversation_id foreign key to public.conversations(id) ON DELETE CASCADE.';
  end if;

  select exists (
    select 1 from pg_catalog.pg_constraint con
    join pg_catalog.pg_class rel on rel.oid = con.conrelid
    join pg_catalog.pg_namespace ns on ns.oid = rel.relnamespace
    where ns.nspname = 'public' and rel.relname = 'messages' and con.contype = 'f'
      and con.confrelid = 'auth.users'::regclass
      and con.conkey = array[(select attnum from pg_catalog.pg_attribute where attrelid = rel.oid and attname = 'user_id')]
  ) into has_user_fk;
  if not has_user_fk then
    raise exception 'Incompatible public.messages schema: expected user_id foreign key to auth.users(id).';
  end if;

  select exists (
    select 1 from pg_catalog.pg_constraint con
    join pg_catalog.pg_class rel on rel.oid = con.conrelid
    join pg_catalog.pg_namespace ns on ns.oid = rel.relnamespace
    where ns.nspname = 'public' and rel.relname = 'messages' and con.contype = 'c'
      and pg_catalog.pg_get_constraintdef(con.oid) ilike '%role%user%assistant%'
  ) into has_role_check;
  if not has_role_check then
    raise exception 'Incompatible public.messages schema: expected role check constraint for user and assistant.';
  end if;
end;
$$;

create index if not exists idx_conversations_user_updated
  on public.conversations (user_id, updated_at desc);
create index if not exists idx_messages_conversation_created
  on public.messages (conversation_id, created_at asc);

alter table public.conversations enable row level security;
alter table public.messages enable row level security;

do $$
begin
  if not exists (select 1 from pg_catalog.pg_policies where schemaname = 'public' and tablename = 'conversations' and policyname = 'Users can view own conversations') then
    create policy "Users can view own conversations" on public.conversations for select using (auth.uid() = user_id);
  end if;
  if not exists (select 1 from pg_catalog.pg_policies where schemaname = 'public' and tablename = 'conversations' and policyname = 'Users can insert own conversations') then
    create policy "Users can insert own conversations" on public.conversations for insert with check (auth.uid() = user_id);
  end if;
  if not exists (select 1 from pg_catalog.pg_policies where schemaname = 'public' and tablename = 'conversations' and policyname = 'Users can update own conversations') then
    create policy "Users can update own conversations" on public.conversations for update using (auth.uid() = user_id) with check (auth.uid() = user_id);
  end if;
  if not exists (select 1 from pg_catalog.pg_policies where schemaname = 'public' and tablename = 'conversations' and policyname = 'Users can delete own conversations') then
    create policy "Users can delete own conversations" on public.conversations for delete using (auth.uid() = user_id);
  end if;
  if not exists (select 1 from pg_catalog.pg_policies where schemaname = 'public' and tablename = 'messages' and policyname = 'Users can view own messages') then
    create policy "Users can view own messages" on public.messages for select using (
      auth.uid() = user_id and exists (select 1 from public.conversations c where c.id = conversation_id and c.user_id = auth.uid())
    );
  end if;
  if not exists (select 1 from pg_catalog.pg_policies where schemaname = 'public' and tablename = 'messages' and policyname = 'Users can insert own messages') then
    create policy "Users can insert own messages" on public.messages for insert with check (
      auth.uid() = user_id and exists (select 1 from public.conversations c where c.id = conversation_id and c.user_id = auth.uid())
    );
  end if;
  if not exists (select 1 from pg_catalog.pg_policies where schemaname = 'public' and tablename = 'messages' and policyname = 'Users can update own messages') then
    create policy "Users can update own messages" on public.messages for update
      using (auth.uid() = user_id and exists (select 1 from public.conversations c where c.id = conversation_id and c.user_id = auth.uid()))
      with check (auth.uid() = user_id and exists (select 1 from public.conversations c where c.id = conversation_id and c.user_id = auth.uid()));
  end if;
  if not exists (select 1 from pg_catalog.pg_policies where schemaname = 'public' and tablename = 'messages' and policyname = 'Users can delete own messages') then
    create policy "Users can delete own messages" on public.messages for delete using (
      auth.uid() = user_id and exists (select 1 from public.conversations c where c.id = conversation_id and c.user_id = auth.uid())
    );
  end if;
end;
$$;
