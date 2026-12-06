-- FolkSense: lets the sign-in screen say "no account with this email — sign up"
-- instead of the generic "email or password is incorrect".
--
-- Run once in Supabase -> SQL Editor -> New query -> Run.
--
-- Returns 'none', 'unconfirmed' or 'confirmed'. It reveals only whether an
-- email is registered (that is the point of the clearer message), never any
-- other user data. Supabase rate-limits the REST API, which limits bulk probing.

create or replace function public.folksense_account_status(p_email text)
returns text
language sql
stable
security definer
set search_path = ''
as $$
  select case
    when u.id is null then 'none'
    when u.email_confirmed_at is null then 'unconfirmed'
    else 'confirmed'
  end
  from (select 1) as one
  left join auth.users as u
    on lower(u.email) = lower(trim(p_email))
  limit 1;
$$;

revoke all on function public.folksense_account_status(text) from public;
grant execute on function public.folksense_account_status(text) to anon, authenticated;
