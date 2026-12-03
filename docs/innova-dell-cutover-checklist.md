# Dell cutover — inventory and acceptance gates

Current scope: PR #55; never remove cloud bytes until each module has an independently verified replacement and backup recovery. No production flags changed by this document.

| Domain | Existing paths / access model | Required cutover |
|---|---|---|
| Evidence | evidencias/new, detail/edit, existing private registry | Signed create/read, immutable reference, owner/admin plus RLS, replacement, historical import |
| Portfolio | PortfolioSections.tsx | Project/section ACL, attachment replacement |
| Messages | mensajes/compartir, ShareSchoolFileButton, mensajes/adjunto | Participant ACL, not public evidence ACL |
| Creative space | CreativeGallery, CreativeAdminEdit, CreativeTemporaryCopy, espacio-creativo APIs | Moderation, consent, temporary expiry, copy from evidence |
| Public vitrinas | ProjectPublicPageEditor, vitrinas/assets | Explicit published asset visibility, never expose private originals |
| Community stories | StoryUploader, stories/review, stories API | Review state, consent, expiry and removal |
| Tracking photos | SeguimientoForm, seguimientos/fotos | Institutional scoped access, archive on deletion |
| Workbooks | promedios import/download/save/restore/editor-config/callback | Service-only reads, versioning, editor callback validation and atomic replacement |
| Share previews | lib/share-preview | Preserve source resource ACL before issuing a scoped link |

Acceptance order: real admin diagnostic + physical 1/10/25/50 MiB benchmark; candidate transport and SQL regression; persistent isolated services and real browser session; historical inventory joined to authorized resource references, checksum and orphan reconciliation; per-domain access tests; separate physical backup and restore; production cutover with cloud read fallback during observation; explicit storage API deletion only after complete recovery verification. R2/Supabase object metadata alone is not proof of backup content. Do not use the unverified 4 TB drive as backup. Capacity 50 MiB is opt-in, default 1 MiB; client, Vercel and Dell must agree. Upload still uses whole-file bounded buffering, not resumable chunks; 240 s receive deadline, unchanged grant TTL 300 s. Slow links may fail closed. Streaming/range efficiency and grant renewal remain separate acceptance requirements.
