-- CreaLab only. REVIEW/STAGING: apply after disposable PostgreSQL tests and migration approval.
-- Archive metadata in a private schema, not in a client-readable table.
-- File bytes remain in the immutable Dell backup/R2 mirror; this is not a physical-delete API.
begin;
create table if not exists private.innova_evidence_archive (
  archive_id bigint generated always as identity primary key,
  evidence_id uuid not null,
  project_id uuid,
  action text not null check (action in ('delete','replace')),
  archived_at timestamptz not null default clock_timestamp(),
  actor_id uuid,
  evidence_snapshot jsonb not null,
  registry_snapshot jsonb,
  portfolio_snapshot jsonb not null default '[]'::jsonb
);
alter table private.innova_evidence_archive enable row level security;
revoke all on private.innova_evidence_archive from public, anon, authenticated;
create index if not exists innova_evidence_archive_evidence_idx
  on private.innova_evidence_archive(evidence_id, archived_at desc);

-- Existing SELECT RLS remains in effect. Restrict the former permissive DELETE
-- policy to authors and existing administrators. Other staff deletion permissions
-- require separate explicit course-scoped authorization tests before rollout.
drop policy if exists "innova_evidence_delete_guard" on public.evidences;
create policy "innova_evidence_delete_guard" on public.evidences
  as restrictive for delete to anon, authenticated
  using (auth.uid() is not null and
    (created_by = auth.uid() or private.is_admin()));

create or replace function private.innova_archive_evidence()
returns trigger language plpgsql security definer set search_path = ''
as $fn$
declare
  v_action text;
  v_registry jsonb;
  v_portfolios jsonb;
begin
  if TG_OP = 'UPDATE' then
    if (OLD.file_url,OLD.file_type,OLD.file_size,OLD.file_name)
       is not distinct from (NEW.file_url,NEW.file_type,NEW.file_size,NEW.file_name) then
      return NEW;
    end if;
    v_action := 'replace';
  else
    v_action := 'delete';
  end if;
  select to_jsonb(r) into v_registry
    from public.innova_r2_evidence_registry r
    where r.evidence_id = OLD.id;
  select coalesce(jsonb_agg(to_jsonb(p)), '[]'::jsonb) into v_portfolios
    from public.portfolio_evidences p where p.evidence_id = OLD.id;
  insert into private.innova_evidence_archive
    (evidence_id,project_id,action,actor_id,evidence_snapshot,registry_snapshot,portfolio_snapshot)
  values (OLD.id,OLD.project_id,v_action,auth.uid(),to_jsonb(OLD),v_registry,v_portfolios);
  if TG_OP = 'DELETE' then return OLD; end if;
  return NEW;
end
$fn$;
revoke all on function private.innova_archive_evidence() from public, anon, authenticated;
drop trigger if exists innova_archive_evidence_before_change on public.evidences;
create trigger innova_archive_evidence_before_change
  before delete or update of file_url,file_type,file_size,file_name
  on public.evidences for each row execute function private.innova_archive_evidence();
-- Prevent client-side physical deletion/overwriting before the Dell backup can run.
-- New uploads may use new object keys; migration jobs use service_role via Storage API.
drop policy if exists "innova_evidence_keep_bytes_delete" on storage.objects;
create policy "innova_evidence_keep_bytes_delete" on storage.objects
  as restrictive for delete to anon, authenticated
  using (bucket_id <> 'evidencias');
drop policy if exists "innova_evidence_keep_bytes_update" on storage.objects;
create policy "innova_evidence_keep_bytes_update" on storage.objects
  as restrictive for update to anon, authenticated
  using (bucket_id <> 'evidencias') with check (bucket_id <> 'evidencias');
commit;
-- Rollback only removes trigger/policy. Preserve archive and backup copies.
-- Retention and restore process must be approved and tested separately.
