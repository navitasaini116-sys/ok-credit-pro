create table if not exists public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  display_name text not null default '',
  currency text not null default 'INR'
    check (currency in ('INR', 'EUR', 'USD', 'GBP')),
  created_at timestamptz not null default now()
);

create table if not exists public.customers (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users (id) on delete cascade,
  name text not null check (length(trim(name)) between 1 and 120),
  phone text not null default '' check (length(phone) <= 40),
  created_at timestamptz not null default now(),
  unique (id, owner_id)
);

create table if not exists public.transactions (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users (id) on delete cascade,
  customer_id uuid not null,
  description text not null check (length(trim(description)) between 1 and 240),
  amount numeric(12, 2) not null check (amount > 0),
  entry_type text not null default 'credit'
    check (entry_type in ('credit', 'payment')),
  status text not null default 'Pending'
    check (status in ('Paid', 'Pending', 'Overdue')),
  due_date date,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  foreign key (customer_id, owner_id)
    references public.customers (id, owner_id) on delete cascade
);

alter table public.transactions
  add column if not exists entry_type text not null default 'credit';
alter table public.transactions
  drop constraint if exists transactions_entry_type_check;
alter table public.transactions
  add constraint transactions_entry_type_check
  check (entry_type in ('credit', 'payment'));

create index if not exists customers_owner_created_idx
  on public.customers (owner_id, created_at desc);
create index if not exists transactions_owner_created_idx
  on public.transactions (owner_id, created_at desc);
create index if not exists transactions_customer_idx
  on public.transactions (customer_id);

alter table public.profiles enable row level security;
alter table public.customers enable row level security;
alter table public.transactions enable row level security;

drop policy if exists "Users manage their own profile" on public.profiles;
create policy "Users manage their own profile"
  on public.profiles for all to authenticated
  using (id = (select auth.uid()))
  with check (id = (select auth.uid()));

drop policy if exists "Users manage their own customers" on public.customers;
create policy "Users manage their own customers"
  on public.customers for all to authenticated
  using (owner_id = (select auth.uid()))
  with check (owner_id = (select auth.uid()));

drop policy if exists "Users manage their own transactions" on public.transactions;
create policy "Users manage their own transactions"
  on public.transactions for all to authenticated
  using (owner_id = (select auth.uid()))
  with check (owner_id = (select auth.uid()));

create or replace function public.set_transaction_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists transactions_set_updated_at on public.transactions;
create trigger transactions_set_updated_at
  before update on public.transactions
  for each row execute function public.set_transaction_updated_at();

grant usage on schema public to authenticated;
grant select, insert, update, delete on public.profiles to authenticated;
grant select, insert, update, delete on public.customers to authenticated;
grant select, insert, update, delete on public.transactions to authenticated;
