#!/usr/bin/env bash
# Disposable isolated DB, same already-installed PG17 image as previous archive tests.
# Accept explicit review SQL path; no production credentials and no network access.
set -euo pipefail
sql="${1:-$(dirname "$0")/innova-dell-evidence-publication.review.sql}"
test -f "$sql"
image=postgres:17-alpine
docker image inspect "$image" >/dev/null || { echo "FAIL: falta imagen local postgres:17-alpine; sin descargas"; exit 1; }
name="crealab-publication-test-$(python3 -c 'import secrets;print(secrets.token_hex(8))')"
cleanup() { docker rm -f "$name" >/dev/null 2>&1 || true; }
trap cleanup EXIT
docker run -d --name "$name" --network none --memory 384m --cpus 1 --tmpfs /var/lib/postgresql/data:rw,size=256m -e POSTGRES_HOST_AUTH_METHOD=trust "$image" >/dev/null
for i in $(seq 1 60); do
  if docker exec "$name" pg_isready -h 127.0.0.1 -U postgres >/dev/null 2>&1; then break; fi
  sleep 1
done
docker exec "$name" pg_isready -h 127.0.0.1 -U postgres >/dev/null
psql_local() { docker exec -i "$name" psql -X -v ON_ERROR_STOP=1 -U postgres "$@"; }
psql_local <<'SQL'
create role anon nologin;
create role authenticated nologin;
create role service_role nologin bypassrls;
create schema private;
create schema auth;
grant usage on schema private,auth to anon,authenticated,service_role;
create function auth.uid() returns uuid language sql stable as
$$select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid$$;
create function private.is_admin() returns boolean language sql stable as $$select false$$;
create table public.profiles(id uuid primary key,blocked boolean);
insert into public.profiles values ('10000000-0000-0000-0000-000000000001',false),('10000000-0000-0000-0000-000000000002',true);
create function public.can_edit_project(p_project_id uuid,p_user_id uuid) returns boolean language sql stable as
$$select p_project_id='20000000-0000-0000-0000-000000000001' and p_user_id='10000000-0000-0000-0000-000000000001'$$;
create table public.evidences (
 id uuid primary key,project_id uuid,created_by uuid,title text not null,description text,type text,drive_url text,tags text[],
 file_url text,file_name text,file_type text,file_size integer,reflexion_aprendizaje text,dificultad text,como_resolvi text,
 herramienta_usada text,uso_ia text,evidencia_tipo text,steam_phase_key text,steam_requirement_key text,steam_version_number integer);
alter table public.evidences enable row level security;
grant select,insert,update,delete on public.evidences to authenticated,anon,service_role;
grant select on public.profiles to service_role;
create policy fixture_all on public.evidences for all using(true) with check(true);
-- Existing archive trigger simulated: must survive, and writes roll back on rejected operations.
create table private.fixture_archive(action text);
create function private.fixture_archive() returns trigger language plpgsql security definer as
$$begin insert into private.fixture_archive values(TG_OP);if TG_OP='DELETE' then return old;end if;return new;end$$;
create trigger archive_capture_evidences before insert or update or delete on public.evidences for each row execute function private.fixture_archive();
SQL
psql_local < "$sql"
psql_local < "$sql"
psql_local <<'SQL'
-- Helper does not elevate privilege. Every test uses a disposable database.
create function public.fixture_publish(
 actor uuid default '10000000-0000-0000-0000-000000000001',
 project uuid default '20000000-0000-0000-0000-000000000001',
 eid uuid default '30000000-0000-0000-0000-000000000001',
 upload uuid default '40000000-0000-0000-0000-000000000001',
 h text default repeat('a',64), m jsonb default '{"title":"Synthetic evidence","type":"documento","tags":["fixture"]}'
) returns text language sql as
$$select public.innova_dell_publish_evidence(actor,project,eid,upload,'file.txt','text/plain',7,h,repeat('b',64),m)$$;
set role authenticated;
do $$begin
 begin perform public.fixture_publish();raise exception 'client published without receipt';exception when insufficient_privilege then null;end;
 begin perform * from public.innova_dell_evidence_uploads;raise exception 'ledger exposed';exception when insufficient_privilege then null;end;
 begin insert into public.evidences(id,title,file_url) values('30000000-0000-0000-0000-000000000009','forged','/api/innova-storage/dell/evidence/forged');raise exception 'forged reference accepted';exception when insufficient_privilege then null;end;
end$$;
reset role;
set role service_role;
do $$begin
 if public.fixture_publish()<>'published' then raise exception 'publication failed';end if;
 if public.fixture_publish()<>'already_published' then raise exception 'idempotency failed';end if;
 begin perform public.fixture_publish(h=>repeat('c',64));raise exception 'conflict accepted';exception when unique_violation then null;end;
 begin perform public.fixture_publish(actor=>'10000000-0000-0000-0000-000000000002');raise exception 'blocked actor accepted';exception when insufficient_privilege then null;end;
 begin perform public.fixture_publish(project=>'20000000-0000-0000-0000-000000000009');raise exception 'unrelated project accepted';exception when insufficient_privilege then null;end;
 begin perform public.fixture_publish(upload=>'40000000-0000-0000-0000-000000000002');raise exception 'existing evidence overwritten';exception when unique_violation then null;end;
 if (select count(*) from public.innova_dell_evidence_uploads)<>1 then raise exception 'unexpected ledger count';end if;
end$$;
reset role;
set role authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000009',false);
do $$begin
 delete from public.evidences where id='30000000-0000-0000-0000-000000000001';
 if found then raise exception 'nonowner deleted Dell record';end if;
 begin update public.evidences set file_url='other' where id='30000000-0000-0000-0000-000000000001';raise exception 'protected reference modified';exception when insufficient_privilege then null;end;
end$$;
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000001',false);
update public.evidences set title='Metadata only' where id='30000000-0000-0000-0000-000000000001';
delete from public.evidences where id='30000000-0000-0000-0000-000000000001';
reset role;
set role service_role;
do $$begin
 if public.fixture_publish()<>'archived' then raise exception 'deleted evidence resurrected';end if;
 if exists(select 1 from public.evidences) or (select count(*) from public.innova_dell_evidence_uploads)<>1 then raise exception 'archive not retained';end if;
end$$;
reset role;
do $$begin
 if (select count(*) from private.fixture_archive)<>3 then raise exception 'existing archive trigger not preserved';end if;
end$$;
SQL
echo "PASS: atomic publication, private ledger, idempotency, conflicts, user restrictions, metadata edits, archive retention and rerun; disposable DB only."
