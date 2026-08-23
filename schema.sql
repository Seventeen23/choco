-- Run this once in the Supabase SQL editor (Project -> SQL Editor -> New query).

create table if not exists users (
    id bigserial primary key,
    telegram_id bigint unique not null,
    name text,
    timezone text default 'UTC+8',
    last_morning date,
    city text,
    created_at timestamptz default now()
);

-- For databases created before the last_morning/city columns existed:
alter table users add column if not exists last_morning date;
alter table users add column if not exists city text;

-- Daily/weekly push stamps (noon check-in, evening check-in, weekly digest):
alter table users add column if not exists last_noon date;
alter table users add column if not exists last_evening date;
alter table users add column if not exists last_weekly_digest date;

create table if not exists todos (
    id bigserial primary key,
    user_id bigint references users(id) on delete cascade,
    title text not null,
    is_done boolean default false,
    due_date timestamptz,
    completed_at timestamptz,
    created_at timestamptz default now()
);

-- Track when todos were completed (weekly digest metric):
alter table todos add column if not exists completed_at timestamptz;

create table if not exists memories (
    id bigserial primary key,
    user_id bigint references users(id) on delete cascade,
    content text not null,
    created_at timestamptz default now()
);

create table if not exists expenses (
    id bigserial primary key,
    user_id bigint references users(id) on delete cascade,
    amount numeric not null,
    category text default 'general',
    note text,
    created_at timestamptz default now()
);

create table if not exists reminders (
    id bigserial primary key,
    user_id bigint references users(id) on delete cascade,
    message text not null,
    remind_at timestamptz not null,
    recurring text,          -- null | 'daily'
    is_sent boolean default false,
    created_at timestamptz default now()
);

create table if not exists chat_history (
    id bigserial primary key,
    user_id bigint references users(id) on delete cascade,
    role text not null,      -- 'user' | 'assistant'
    content text not null,
    created_at timestamptz default now()
);

create index if not exists idx_todos_user on todos(user_id);
create index if not exists idx_expenses_user on expenses(user_id);
create index if not exists idx_reminders_due on reminders(remind_at) where is_sent = false;
create index if not exists idx_chat_user_time on chat_history(user_id, created_at);
create index if not exists idx_memories_user on memories(user_id);
