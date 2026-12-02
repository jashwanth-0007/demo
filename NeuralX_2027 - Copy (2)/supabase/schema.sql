-- Run this entire file in Supabase Dashboard > SQL Editor.
create extension if not exists pgcrypto;

create table if not exists public.problem_statements (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  domain text not null default 'All domains',
  description text,
  is_active boolean not null default true,
  created_at timestamptz not null default now()
);

create table if not exists public.teams (
  id uuid primary key default gen_random_uuid(),
  team_code text unique not null,
  domain text not null,
  created_by uuid not null,
  leader_email text not null,
  problem_id uuid references public.problem_statements(id) on delete set null,
  status text not null default 'registered'
    check (status in ('registered','ppt_submitted','shortlisted','not_shortlisted','payment_submitted','selected','attended')),
  ppt_path text,
  ppt_submitted_at timestamptz,
  utr_number text,
  payment_screenshot_path text,
  payment_verified boolean not null default false,
  created_at timestamptz not null default now()
);

create table if not exists public.team_members (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams(id) on delete cascade,
  name text not null,
  reg_no text not null,
  college text not null,
  mobile text not null,
  email text not null,
  is_leader boolean not null default false,
  created_at timestamptz not null default now()
);

create index if not exists teams_created_by_idx on public.teams(created_by);
create index if not exists team_members_team_id_idx on public.team_members(team_id);
create index if not exists teams_status_idx on public.teams(status);

-- Server uses the Supabase service-role key; browser does not access these tables directly.
alter table public.problem_statements enable row level security;
alter table public.teams enable row level security;
alter table public.team_members enable row level security;

revoke all on public.problem_statements from anon, authenticated;
revoke all on public.teams from anon, authenticated;
revoke all on public.team_members from anon, authenticated;

-- Add your real problem statements below. Replace examples before opening registration.
insert into public.problem_statements (title, domain, description) values
('Problem Statement 01 - Replace with official title', 'AI & Data Science', 'Replace this description with the official problem statement.'),
('Problem Statement 02 - Replace with official title', 'Full Stack Development', 'Replace this description with the official problem statement.'),
('Problem Statement 03 - Replace with official title', 'Cybersecurity', 'Replace this description with the official problem statement.')
on conflict do nothing;

-- Create a PRIVATE Storage bucket named neuralx-files in Storage dashboard.
-- Do not make it public. Server-side service-role uploads and signed URLs are used.
