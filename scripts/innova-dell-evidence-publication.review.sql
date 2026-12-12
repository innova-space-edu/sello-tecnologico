-- REVIEW/STAGING ONLY. Apply only after disposable PostgreSQL tests,
-- verified read integration and explicit cutover. Existing archive trigger stays intact.
begin;
create table if not exists public.innova_dell_evidence_uploads (
  upload_id uuid primary key,
  evidence_id uuid not null,
  project_id uuid not null,
  actor_id uuid not null,
  filename text not null check (length(filename) between 1 and 255),
  mime_type text not null check (length(mime_type) between 1 and 128),
  size_bytes integer not null check (size_bytes between 1 and 52428800),
  sha256 text not null check (sha256 ~ '^[a-f0-9]{64}$'),
  encrypted_sha256 text not null check (encrypted_sha256 ~ '^[a-f0-9]{64}$'),
  published_at timestamptz not null default clock_timestamp()
);
-- Existing staging schemas retain their old check unless explicitly replaced.
-- This reviewed migration is not applied automatically; the application/gateway retain 1 MiB unless enabled.
alter table public.innova_dell_evidence_uploads drop constraint if exists innova_dell_evidence_uploads_size_bytes_check;
alter table public.innova_dell_evidence_uploads add constraint innova_dell_evidence_uploads_size_bytes_check check (size_bytes between 1 and 52428800);
-- No FK cascade: retain the immutable upload reference even when an evidence is removed.
alter table public.innova_dell_evidence_uploads enable row level security;
revoke all on public.innova_dell_evidence_uploads from public, anon, authenticated, service_role;
grant select,insert on public.innova_dell_evidence_uploads to service_role;
create index if not exists innova_dell_evidence_uploads_evidence_idx
  on public.innova_dell_evidence_uploads(evidence_id);

-- The web server must independently authenticate the actor, check institutional
-- consent and verify the Dell receipt before calling this service-role-only RPC.
-- New evidence only. Replacement requires a separate compare-and-swap protocol.
create or replace function public.innova_dell_publish_evidence(
  p_actor_id uuid,p_project_id uuid,p_evidence_id uuid,p_upload_id uuid,
  p_filename text,p_mime_type text,p_size_bytes integer,p_sha256 text,
  p_encrypted_sha256 text,p_metadata jsonb
) returns text language plpgsql security invoker set search_path=''
as $fn$
declare
  v_previous public.innova_dell_evidence_uploads%rowtype;
  v_url text;
begin
  if p_actor_id is null or p_project_id is null or p_evidence_id is null or p_upload_id is null or
     p_filename is null or length(p_filename) not between 1 and 255 or
     p_filename ~ '[[:cntrl:]/]' or position(chr(92) in p_filename)>0 or
     p_mime_type is null or length(p_mime_type)>128 or p_mime_type !~ '^[A-Za-z0-9.+-]+/[A-Za-z0-9.+-]+$' or
     p_size_bytes is null or p_size_bytes not between 1 and 52428800 or
     p_sha256 is null or p_sha256 !~ '^[a-f0-9]{64}$' or
     p_encrypted_sha256 is null or p_encrypted_sha256 !~ '^[a-f0-9]{64}$' or
     p_metadata is null or jsonb_typeof(p_metadata)<>'object' or octet_length(p_metadata::text)>16384
  then raise exception 'invalid publication metadata' using errcode='22023'; end if;
  if not exists(select 1 from public.profiles where id=p_actor_id and blocked is false) or
     public.can_edit_project(p_project_id,p_actor_id) is distinct from true
  then raise exception 'project access denied' using errcode='42501'; end if;

  -- Serialize retries of the same upload and preserve the existing evidence on conflicts.
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_upload_id::text,0));
  v_url := '/api/innova-storage/dell/evidence/'||p_evidence_id::text||'/'||p_upload_id::text;
  select * into v_previous from public.innova_dell_evidence_uploads where upload_id=p_upload_id;
  if found then
    if (v_previous.evidence_id,v_previous.project_id,v_previous.actor_id,v_previous.filename,
        v_previous.mime_type,v_previous.size_bytes,v_previous.sha256,v_previous.encrypted_sha256)
       is distinct from (p_evidence_id,p_project_id,p_actor_id,p_filename,p_mime_type,p_size_bytes,p_sha256,p_encrypted_sha256)
    then raise exception 'upload identity conflict' using errcode='23505'; end if;
    if exists(select 1 from public.evidences e where e.id=p_evidence_id and e.project_id=p_project_id
              and e.created_by=p_actor_id and e.file_url=v_url and e.file_name=p_filename
              and e.file_type=p_mime_type and e.file_size=p_size_bytes)
    then return 'already_published'; end if;
    -- Never recreate deleted/changed evidence on a retried request.
    return 'archived';
  end if;

  if exists(select 1 from jsonb_object_keys(p_metadata) k where k not in
    ('title','description','type','drive_url','tags','reflexion_aprendizaje','dificultad','como_resolvi',
     'herramienta_usada','uso_ia','evidencia_tipo','steam_phase_key','steam_requirement_key','steam_version_number'))
     or jsonb_typeof(p_metadata->'title') is distinct from 'string'
     or length(trim(p_metadata->>'title')) not between 1 and 200
     or coalesce(p_metadata->>'type','documento') not in ('documento','foto','video','enlace','presentación','código')
     or (p_metadata ? 'tags' and jsonb_typeof(p_metadata->'tags') is distinct from 'array')
  then raise exception 'invalid evidence fields' using errcode='22023'; end if;

  insert into public.evidences(id,project_id,created_by,title,description,type,drive_url,tags,file_url,file_name,file_type,file_size,
    reflexion_aprendizaje,dificultad,como_resolvi,herramienta_usada,uso_ia,evidencia_tipo,steam_phase_key,steam_requirement_key,steam_version_number)
  values(p_evidence_id,p_project_id,p_actor_id,trim(p_metadata->>'title'),p_metadata->>'description',coalesce(p_metadata->>'type','documento'),
    p_metadata->>'drive_url',array(select jsonb_array_elements_text(coalesce(p_metadata->'tags','[]'::jsonb))),
    v_url,p_filename,p_mime_type,p_size_bytes,p_metadata->>'reflexion_aprendizaje',p_metadata->>'dificultad',
    p_metadata->>'como_resolvi',p_metadata->>'herramienta_usada',p_metadata->>'uso_ia',p_metadata->>'evidencia_tipo',
    p_metadata->>'steam_phase_key',p_metadata->>'steam_requirement_key',(p_metadata->>'steam_version_number')::integer);
  insert into public.innova_dell_evidence_uploads(upload_id,evidence_id,project_id,actor_id,filename,mime_type,size_bytes,sha256,encrypted_sha256)
  values(p_upload_id,p_evidence_id,p_project_id,p_actor_id,p_filename,p_mime_type,p_size_bytes,p_sha256,p_encrypted_sha256);
  return 'published';
end
$fn$;
revoke all on function public.innova_dell_publish_evidence(uuid,uuid,uuid,uuid,text,text,integer,text,text,jsonb) from public,anon,authenticated;
grant execute on function public.innova_dell_publish_evidence(uuid,uuid,uuid,uuid,text,text,integer,text,text,jsonb) to service_role;

-- Prevent ordinary clients from forging local references or moving existing Dell
-- files to a different resource/project. Metadata-only edits remain available.
create or replace function private.innova_dell_protect_reference()
returns trigger language plpgsql security invoker set search_path=''
as $fn$
declare v_prefix constant text := '/api/innova-storage/dell/evidence/';
begin
  if current_user not in ('anon','authenticated') then return new; end if;
  if TG_OP='INSERT' then
    if left(coalesce(new.file_url,''),length(v_prefix))=v_prefix then
      raise exception 'verified publication required' using errcode='42501';
    end if;
  elsif (left(coalesce(old.file_url,''),length(v_prefix))=v_prefix or left(coalesce(new.file_url,''),length(v_prefix))=v_prefix)
     and (old.id,old.project_id,old.created_by,old.file_url,old.file_type,old.file_name,old.file_size)
      is distinct from (new.id,new.project_id,new.created_by,new.file_url,new.file_type,new.file_name,new.file_size)
  then raise exception 'verified publication required' using errcode='42501'; end if;
  return new;
end
$fn$;
revoke all on function private.innova_dell_protect_reference() from public,anon,authenticated;
drop trigger if exists innova_dell_protect_reference on public.evidences;
create trigger innova_dell_protect_reference before insert or update on public.evidences
  for each row execute function private.innova_dell_protect_reference();

-- Restrict deletion only for new Dell records. The historical ledger/bytes survive.
drop policy if exists innova_dell_delete_guard on public.evidences;
create policy innova_dell_delete_guard on public.evidences as restrictive for delete to anon,authenticated
using (left(coalesce(file_url,''),length('/api/innova-storage/dell/evidence/'))<>'/api/innova-storage/dell/evidence/'
 or (auth.uid() is not null and (created_by=auth.uid() or private.is_admin())));
commit;
