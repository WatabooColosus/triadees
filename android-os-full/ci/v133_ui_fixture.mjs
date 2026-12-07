import { chromium } from 'playwright';
import assert from 'node:assert/strict';
import { mkdir } from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';

await mkdir('screens',{recursive:true});
const browser=await chromium.launch({headless:true});
try {
 for(const [width,height] of [[900,1200],[1200,900],[390,844]]){
  const page=await browser.newPage({viewport:{width,height}});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{
   const now=Date.now();
   const resident={scope:'resident_rust_observer_v132',scheduler:'existing_android_monitor',status:'OBSERVED',observed_at_ms:now,cycle:6,interruptions:0,modelCalls:0,authorizesLearning:false,authorizesMissions:false,personalMemoryConnected:false,reviewedLessons:1,relations:7,experiences:3,activeNeurons:2,formationBacklog:{status:'OBSERVED',schema:1,authorizesLearning:false,research:0,vocabulary:0,conflicts:0,review:0,budget:0,staged:0,pendingAssessment:0,interrupted:0}};
   const device={localAuthenticated:true,localUser:'fixture',running:true,residentRequested:false,localBusy:false,ram:2831,total:8192,battery:87,temp:31,disk:186,native:{thermal:0},checks:{scope:'resource_heartbeat_only',timestamp:now,rustCore:{resident},bloodEngine:{scope:'shared_native_engine_instantaneous',state:'empty_at_sample',sampleDurationMs:1,sampleElapsedMs:100,reservation:false,authorizesInference:false,authorizesDownload:false,retainsModelBetweenCalls:false}}};
   window.fixtureActions=[];
   window.fixtureDevice=device;
   window.Triade={
    state:()=>JSON.stringify(device),
    action:x=>{window.fixtureActions.push(x);if(x==='supervisorStop')device.running=false;},
    call:(id,op)=>queueMicrotask(()=>window.nativeReply(id,op==='localStatus'?{checked_at_ms:Date.now(),sqlite:'ok',foreign_keys_ok:true,runner_connected:false,semantic_index_count:0,semantic_search_available:true}:op==='localList'?{conversations:[]}:{}))
   };
  });
  await page.goto(pathToFileURL(resolve('index.html')).href);
  await page.locator('.organism-map').waitFor();
  const noOverflow=async()=>{
   const result=await page.evaluate(()=>({width:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth}));
   assert.ok(result.scroll<=result.width+2,JSON.stringify(result));
  };
  await noOverflow();
  assert.equal(await page.locator('.organism-map .organism-node').count(),9);
  await page.screenshot({path:'screens/home-'+width+'x'+height+'.png',fullPage:true});
  for(const [id,title] of [['central','Central'],['creator','Creadora'],['trainer','Formadora'],['hypothalamus','Hipotálamo'],['crystal','Cristal'],['qualia','Qualia'],['blood','Blood'],['bodega','Bodega'],['pulse','Supervisor']]){
   await page.locator('.organism-map .organ-'+id).click();
   await page.locator('.sectiontitle').filter({hasText:title}).waitFor();
   await noOverflow();
   if(id==='central'){
    const button=page.getByRole('button',{name:'Consultar Central simbólica',exact:true});
    assert.ok(await button.isEnabled());await button.click();
   }
   if(id==='qualia'){
    assert.equal(await page.locator('.organism-metrics strong').count(),8);
    assert.equal(await page.locator('.organism-metrics strong').first().textContent(),'0');
   }
   if(id==='creator'){
    await page.getByRole('button',{name:'Abrir centro de formación'}).click();
    await page.locator('.sectiontitle').filter({hasText:'Formación'}).waitFor();
    await page.getByRole('button',{name:/Enseñar geometría/i}).click();
    await page.screenshot({path:'screens/formation-'+width+'x'+height+'.png',fullPage:true});
   }
   await page.locator('.subhead button').first().click();
   await page.locator('.organism-map').waitFor();
  }
  await page.getByRole('button',{name:'Detener vigilancia',exact:true}).first().click();
  await page.getByRole('button',{name:'Activar vigilancia',exact:true}).first().waitFor();
  assert.equal(await page.locator('.organism-map .evidence-observed').count(),0);
  assert.deepEqual(await page.evaluate(()=>window.fixtureActions),['residentPreview','residentTeach:geometry','supervisorStop']);
  assert.deepEqual(errors,[]);
  await page.close();
  console.log('V133_UI_FIXTURE_PASS '+width+'x'+height+' navigation=9 actions=3 stale_hidden=true');
 }
}finally{await browser.close();}
