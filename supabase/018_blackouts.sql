create table if not exists hydra.blackouts (
  tag          text primary key check (tag ~ '^[a-z0-9][a-z0-9 _-]{0,23}$'),
  manual_until double precision not null default 0,
  skip_until   double precision not null default 0,
  days         int[] not null default '{}',
  starts_at    text not null default '',
  ends_at      text not null default ''
);

alter table hydra.blackouts enable row level security;

create or replace function public.hydra_blackouts_list(p_secret text)
returns table (
  tag text, manual_until double precision, skip_until double precision,
  days int[], starts_at text, ends_at text
)
language plpgsql
security definer
set search_path = hydra, public
as $$
#variable_conflict use_column
begin
  perform hydra.assert_secret(p_secret);
  return query
    select b.tag, b.manual_until, b.skip_until, b.days, b.starts_at, b.ends_at
      from hydra.blackouts b order by b.tag;
end;
$$;

create or replace function public.hydra_blackout_set(
  p_secret       text,
  p_tag          text,
  p_manual_until double precision,
  p_skip_until   double precision,
  p_days         int[],
  p_starts_at    text,
  p_ends_at      text
)
returns table (tag text)
language plpgsql
security definer
set search_path = hydra, public
as $$
#variable_conflict use_column
begin
  perform hydra.assert_secret(p_secret);
  return query
    insert into hydra.blackouts as b
      (tag, manual_until, skip_until, days, starts_at, ends_at)
    values (
      p_tag,
      coalesce(p_manual_until, 0),
      coalesce(p_skip_until, 0),
      coalesce(p_days, '{}'),
      coalesce(p_starts_at, ''),
      coalesce(p_ends_at, '')
    )
    on conflict (tag) do update
       set manual_until = excluded.manual_until,
           skip_until   = excluded.skip_until,
           days         = excluded.days,
           starts_at    = excluded.starts_at,
           ends_at      = excluded.ends_at
    returning b.tag;
end;
$$;

create or replace function public.hydra_blackout_remove(p_secret text, p_tag text)
returns table (tag text)
language plpgsql
security definer
set search_path = hydra, public
as $$
#variable_conflict use_column
begin
  perform hydra.assert_secret(p_secret);
  return query
    delete from hydra.blackouts as b where b.tag = p_tag returning b.tag;
end;
$$;

revoke all on function public.hydra_blackouts_list(text) from public;
revoke all on function public.hydra_blackout_set(text, text, double precision, double precision, int[], text, text) from public;
revoke all on function public.hydra_blackout_remove(text, text) from public;

grant execute on function public.hydra_blackouts_list(text) to anon, authenticated;
grant execute on function public.hydra_blackout_set(text, text, double precision, double precision, int[], text, text) to anon, authenticated;
grant execute on function public.hydra_blackout_remove(text, text) to anon, authenticated;
