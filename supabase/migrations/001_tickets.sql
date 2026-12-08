create table public.tickets (
  event_id text primary key,
  ticket_id uuid not null unique,
  message text not null,
  routes jsonb not null,
  work_order jsonb,
  replies jsonb not null,
  history jsonb not null,
  review_reasons jsonb not null,
  review_status text not null check (review_status in ('none', 'pending', 'approved', 'rejected')),
  review_note text not null default '',
  created_at timestamptz not null,
  reviewed_at timestamptz
);
create index tickets_pending_created on public.tickets (created_at desc)
  where review_status = 'pending';
alter table public.tickets enable row level security;
revoke all on public.tickets from anon, authenticated;
grant select, insert, update on public.tickets to service_role;

