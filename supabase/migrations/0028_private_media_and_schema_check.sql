-- =============================================================================
-- 0028_private_media_and_schema_check — before the pilot: customer media is
-- private, and a deployment can tell it is running on the schema it was built for.
-- =============================================================================

-- The bucket every stored object lives in (media/storage.py) is private: no
-- public URL serves it, and the server reaches it with the project's secret
-- key. Who may see an object is decided by the API — a path read under
-- row-level security, or a link it signed — never by holding the public key.
-- Made here rather than in a dashboard so that every project, the pilot's
-- included, gets it the same way. A laptop and CI have no Storage: skipped.
do $$
begin
  if exists (select 1 from pg_namespace where nspname = 'storage') then
    insert into storage.buckets (id, name, public)
    values ('media', 'media', false)
    on conflict (id) do update set public = false;
  end if;
end $$;

-- The API and the worker refuse to start while a migration they shipped with
-- is not applied (db/session.py). They ask as themselves, so they may read the
-- ledger — and only read it: the runner revokes everything else on every run.
grant select on public.schema_migrations to dealerai_app;
