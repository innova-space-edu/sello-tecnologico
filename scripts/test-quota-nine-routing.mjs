import assert from 'node:assert/strict'
import fs from 'node:fs'
import ts from 'typescript'
const source=fs.readFileSync('src/lib/innova-storage/local-pilot.ts','utf8')
const js=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext},reportDiagnostics:true})
assert.equal(js.diagnostics?.length,0)
const m=await import('data:text/javascript;base64,'+Buffer.from(js.outputText).toString('base64'))
const nine=[...m.QUOTA_NINE_IDS]
assert.equal(nine.length,9)
assert.equal(m.LOCAL_DISK_IDS.size,14)
const old=[...m.LOCAL_DISK_IDS].find(id=>!m.QUOTA_NINE_IDS.has(id))
const external='https://example.test/replacement.mp4'
const originals=new Map([["6eaf54f1-25b7-4be9-a7ac-d3e9db241a1a","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/d26fe332-2d4c-4ac1-947f-8bb5d2942a25/1788963210837.mp4"],["78570e09-2a95-47a7-844e-45ae6b2ed224","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/d26fe332-2d4c-4ac1-947f-8bb5d2942a25/1788360067536.mp4"],["ffd596aa-a7af-4aa4-a335-577388e54661","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/0177fa7c-32e8-4aae-b341-af3c001e8a62/1788397648855.mov"],["dd945382-7d6f-4a03-af86-90363a507d93","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/0177fa7c-32e8-4aae-b341-af3c001e8a62/1788397709951.mov"],["f881bf71-2eb4-4adc-9758-de17edb2e8b9","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/d26fe332-2d4c-4ac1-947f-8bb5d2942a25/1788962507051.mp4"],["868b1428-0978-4dc9-ab32-af899f55570a","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/0177fa7c-32e8-4aae-b341-af3c001e8a62/1787755947275.mov"],["a30f2f96-5db1-4ee3-bce7-f31315812643","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/4ab06137-29ab-4178-9be1-c4ae4068edfb/1788527522086.mp4"],["468c2b98-90da-4bfe-981e-39fda95fd803","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/4ab06137-29ab-4178-9be1-c4ae4068edfb/1787930944572.mp4"],["d3b19b72-24db-41a0-a668-4d4c5f93b8fa","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/0177fa7c-32e8-4aae-b341-af3c001e8a62/1788397919323.mov"]])
process.env.NEXT_PUBLIC_INNOVA_STORAGE_DELL_ENABLED='true'
process.env.NEXT_PUBLIC_INNOVA_STORAGE_DELL_EVIDENCE_IDS=old
delete process.env.NEXT_PUBLIC_INNOVA_STORAGE_QUOTA_NINE_ENABLED
for(const id of nine){assert.equal(m.privateEvidenceEnabled(id),false);assert.equal(m.evidenceFileHref(id,external),external)}
assert.equal(m.privateEvidenceEnabled(old),true)
assert.equal(m.evidenceFileHref(old,external),external)
process.env.NEXT_PUBLIC_INNOVA_STORAGE_QUOTA_NINE_ENABLED='true'
for(const id of nine){
 assert.equal(m.privateEvidenceEnabled(id),true)
 assert.equal(m.evidenceFileHref(id,originals.get(id)),'/evidencias/'+id)
 assert.equal(m.evidenceFileHref(id,external),external)
 assert.equal(m.privateFileEnabled(id,external),false)
 assert.equal(m.privateFileEnabled(id,originals.get(id)),true)
 assert.equal(m.evidenceFileHref(id,null),null)
 assert.equal(m.localMediaPath(id,'/v1/evidences/'+id+'/media/'+'a'.repeat(43)),true)
 assert.equal(m.localMediaPath(id,'/v1/evidences/'+old+'/media/'+'a'.repeat(43)),false)
}
assert.equal(m.privateEvidenceEnabled('unknown'),false)
assert.equal(m.evidenceFileHref('unknown',external),external)
process.env.NEXT_PUBLIC_INNOVA_STORAGE_DELL_ENABLED='false'
assert.equal(m.privateEvidenceEnabled(nine[0]),false)
assert.equal(m.evidenceFileHref(nine[0],external),external)
console.log('PASS: nine explicit IDs, five preserved, default disabled, feature gated, scoped ticket paths')
