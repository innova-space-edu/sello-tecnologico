#!/usr/bin/env bash
# Disposable DB only. No production credentials or external network.
set -euo pipefail
cd "$(dirname "$0")/.."
image="${INNOVA_TEST_PG_IMAGE:-postgres:17-alpine}"
docker image inspect "$image" >/dev/null || { echo "Falta imagen local $image; sin descargas"; exit 1; }
name="crealab-archive-test-$(python3 -c 'import secrets; print(secrets.token_hex(8))')"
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
create schema auth;
create schema private;
create schema storage;
grant usage on schema auth,private,storage to authenticated,anon;
create function auth.uid() returns uuid language sql stable as
$$select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid$$;
-- Synthetic role fixture only; real production admin function remains untouched.
create function private.is_admin() returns boolean language sql stable as
$$select auth.uid()='10000000-0000-0000-0000-000000000003'::uuid$$;
create table public.evidences (
 id uuid primary key, project_id uuid, created_by uuid, file_url text,
 file_type text, file_size bigint, file_name text, title text
);
create table public.innova_r2_evidence_registry (evidence_id uuid primary key,source_key text,sha256 text,enabled boolean);
create table public.portfolio_evidences (id bigint primary key, evidence_id uuid references public.evidences(id) on delete cascade);
create table storage.objects (id bigint primary key,bucket_id text,name text);
alter table public.evidences enable row level security;
alter table storage.objects enable row level security;
grant select,update,delete on public.evidences,storage.objects to authenticated,anon;
create policy fixture_select on public.evidences for select using(true);
create policy fixture_delete on public.evidences for delete using(true);
create policy fixture_update on public.evidences for update using(true) with check(true);
create policy fixture_storage_all on storage.objects for all using(true) with check(true);
insert into public.evidences values
 ('20000000-0000-0000-0000-000000000001','30000000-0000-0000-0000-000000000001','10000000-0000-0000-0000-000000000001','old-url','video/mp4',100,'original.mp4','test'),
 ('20000000-0000-0000-0000-000000000002','30000000-0000-0000-0000-000000000001','10000000-0000-0000-0000-000000000001','second-url','video/mp4',100,'other.mp4','test2');
insert into public.innova_r2_evidence_registry values ('20000000-0000-0000-0000-000000000001','test.mp4',repeat('a',64),true);
insert into public.portfolio_evidences values(1,'20000000-0000-0000-0000-000000000001');
insert into storage.objects values (1,'evidencias','test.mp4'),(2,'other','other.mp4');
SQL
psql_local < scripts/innova-storage-evidence-archive.review.sql
psql_local < scripts/innova-storage-evidence-archive.review.sql
psql_local <<'SQL'
set role authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000002',false);
do $$begin
 delete from public.evidences where id='20000000-0000-0000-0000-000000000001';
 if found then raise exception 'nonowner delete allowed'; end if;
 begin
   perform * from private.innova_evidence_archive;
   raise exception 'archive exposed';
 exception when insufficient_privilege then null; end;
 delete from storage.objects where id=1;
 if found then raise exception 'physical delete allowed'; end if;
 update storage.objects set name='changed' where id=1;
 if found then raise exception 'physical update allowed'; end if;
 delete from storage.objects where id=2;
 if not found then raise exception 'other bucket impacted'; end if;
end$$;
reset role;
do $$begin
 if (select count(*) from private.innova_evidence_archive)<>0 then raise exception 'unauthorized archive mutation'; end if;
end$$;
set role authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000001',false);
update public.evidences set title='edited' where id='20000000-0000-0000-0000-000000000001';
update public.evidences set file_url='old-url' where id='20000000-0000-0000-0000-000000000001';
update public.evidences set file_url='new-url',file_name='new.mp4' where id='20000000-0000-0000-0000-000000000001';
delete from public.evidences where id='20000000-0000-0000-0000-000000000001';
reset role;
do $$begin
 if (select count(*) from private.innova_evidence_archive)<>2 then raise exception 'expected replace and delete'; end if;
 if not exists(select 1 from private.innova_evidence_archive where action='replace' and evidence_snapshot->>'file_url'='old-url' and registry_snapshot->>'source_key'='test.mp4') then raise exception 'old file metadata missing'; end if;
 if not exists(select 1 from private.innova_evidence_archive where action='delete' and evidence_snapshot->>'file_url'='new-url' and jsonb_array_length(portfolio_snapshot)=1) then raise exception 'delete snapshot missing'; end if;
 if exists(select 1 from public.portfolio_evidences) then raise exception 'cascade unexpected'; end if;
 if not exists(select 1 from storage.objects where id=1 and name='test.mp4') then raise exception 'original bytes reference removed'; end if;
end$$;
set role anon;
select set_config('request.jwt.claim.sub','',false);
do $$begin
 delete from public.evidences where id='20000000-0000-0000-0000-000000000002';
 if found then raise exception 'anonymous delete'; end if;
end$$;
reset role;
set role authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000003',false);
delete from public.evidences where id='20000000-0000-0000-0000-000000000002';
reset role;
do $$begin
 if (select count(*) from private.innova_evidence_archive)<>3 or exists(select 1 from public.evidences) then raise exception 'admin delete did not archive'; end if;
end$$;
SQL
echo "PASS: archivo privado, reemplazo, cascada, borrado autor/admin, no propietario/anon bloqueados, bytes protegidos, otro bucket intacto, migración idempotente."
echo "PASS: base descartable; producción intacta."
