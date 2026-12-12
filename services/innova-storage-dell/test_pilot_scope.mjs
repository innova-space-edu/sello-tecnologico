import test from 'node:test'
import assert from 'node:assert/strict'
import {existsSync} from 'node:fs'
const file=existsSync(new URL('../../src/lib/innova-storage/pilot-scope.ts',import.meta.url))?'../../src/lib/innova-storage/pilot-scope.ts':'./pilot-scope.ts'
const {pilotConfigured,pilotAllows}=await import(file)
const U='10000000-0000-0000-0000-000000000001',P='20000000-0000-0000-0000-000000000001',V='30000000-0000-0000-0000-000000000001'
const env={VERCEL_ENV:'preview',VERCEL_GIT_COMMIT_REF:'feat/crealab-dell-only-storage',INNOVA_DELL_PILOT_USERS:U,INNOVA_DELL_PILOT_PROJECTS:P}
test('explicit pilot scope',()=>{assert.equal(pilotConfigured(env),true);assert.equal(pilotAllows(env,U,P),true);assert.equal(pilotAllows(env,U),true)})
test('denies production, wrong branch and missing lists',()=>{
 for(const e of [{...env,VERCEL_ENV:'production'},{...env,VERCEL_GIT_COMMIT_REF:'main'},{...env,INNOVA_DELL_PILOT_USERS:undefined},{...env,INNOVA_DELL_PILOT_PROJECTS:''}]){
  assert.equal(pilotConfigured(e),false);assert.equal(pilotAllows(e,U,P),false)
 }
})
test('no wildcard or partially valid configuration',()=>{
 for(const value of ['*',U+',',U+',bad',U+','+U,Array(33).fill(U).join(',')])assert.equal(pilotConfigured({...env,INNOVA_DELL_PILOT_USERS:value}),false)
})
test('wrong actor/project and null project denied',()=>{
 for(const [u,p] of [[V,P],[U,V],[U,null],[null,P]])assert.equal(pilotAllows(env,u,p),false)
})
