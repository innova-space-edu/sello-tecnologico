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
const external='https://example.test/original.mp4'
process.env.NEXT_PUBLIC_INNOVA_STORAGE_DELL_ENABLED='true'
process.env.NEXT_PUBLIC_INNOVA_STORAGE_DELL_EVIDENCE_IDS=old
delete process.env.NEXT_PUBLIC_INNOVA_STORAGE_QUOTA_NINE_ENABLED
for(const id of nine){assert.equal(m.privateEvidenceEnabled(id),false);assert.equal(m.evidenceFileHref(id,external),external)}
assert.equal(m.privateEvidenceEnabled(old),true)
assert.equal(m.evidenceFileHref(old,external),external)
process.env.NEXT_PUBLIC_INNOVA_STORAGE_QUOTA_NINE_ENABLED='true'
for(const id of nine){
 assert.equal(m.privateEvidenceEnabled(id),true)
 assert.equal(m.evidenceFileHref(id,external),'/evidencias/'+id)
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
