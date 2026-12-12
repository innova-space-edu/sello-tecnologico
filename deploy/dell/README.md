# CreaLab Dell candidate — V9.0 preparation

This is an isolated candidate packaging, not a production release. Keep existing Vercel, Supabase and R2 untouched. Reuse PR #55; do not switch DNS, modify Funnel, or enable write/read/publish flags. The pilot repair V8.3.1 must first be completed and verified on the host.

## Build gate
- Checkout the exact reviewed PR commit into a private temporary directory on Dell; verify its commit and SHA256 manifest of tracked files. Build only from tracked source (no copied production .env).
- Select an existing reviewed Node 22 Debian image by digest (`node@sha256:...`), use npm lockfile, and run typecheck/lint separately because existing Next config ignores type errors. Do not install new global dependencies or pull an unreviewed mutable tag.
- Configure a separate Supabase candidate instance with synthetic users and data, and a browser-reachable candidate URL. No production credentials or URLs; public browser URL and anon key are build-time values and must match runtime. Verify the URL belongs to the isolated instance before building. Service keys are runtime-only, never in the build context or Docker arguments.
- From checkout root, after setting NODE_IMAGE and the two candidate public environment variables, run:
  `docker build -f Dockerfile.dell --build-arg NODE_IMAGE --build-arg NEXT_PUBLIC_SUPABASE_URL --build-arg NEXT_PUBLIC_SUPABASE_ANON_KEY -t crealab-dell:candidate-v9 .`
- Inspect image ID and record SHA256 manifest. Set CREALAB_CANDIDATE_IMAGE to the exact local image and CREALAB_CANDIDATE_ENV to a root/owner-readable 0600 file outside repository; do not print or commit it. Run `docker compose -f deploy/dell/compose.candidate.yaml config --quiet` then `docker compose -f deploy/dell/compose.candidate.yaml up -d --no-build --pull never`. No external port exposed. Port 3460 must be free. The healthcheck is TCP readiness, not application certification. Check real routes, role access, session, permissions and logs before any public route.
- Rollback candidate only: `docker compose -f deploy/dell/compose.candidate.yaml down`. Never use `down -v` on existing stacks.

## Remaining acceptance gates
1. V8.3.1 host repair and real pilot smoke (existing 1 MiB limit). Stable ClamAV address across Docker recreation remains unresolved; maintain exact /32 allowlist, no broad permission.
2. Build and restore separate local PostgreSQL/Auth/API/Realtime/Storage candidate; preserve UUIDs, hashes, identities, RLS, functions, triggers and extensions; verify counts and role permissions. Rotate candidate JWT/signing keys and test new sessions.
3. Reconcile all six storage buckets plus R2 and historical references by content SHA256; preserve module-specific ACL and expiry. Verify encrypted restores from a separate physical backup. Do not use suspect 4 TB disk.
4. Certify every module from the cutover checklist with synthetic accounts, then controlled real sessions and data migration. Benchmark slow/large uploads, memory, CPU, and recovery. No production changes before approved acceptance and rollback.
5. Only after final synchronization, tested restoration and owner approval, switch Cloudflare origin to candidate; retain Vercel/Supabase/R2 rollback. Remove cloud data only after separate explicit verified retirement.

No Docker build, restore, live deployment or cutover is certified by these files.
