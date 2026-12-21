import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { extensionAction, parseToolResult, ExtensionBrowserBackend } from './extension-browser-backend.mjs';

test('only parses result; never returns connection URL or code transcript',()=>{
  const result=parseToolResult({content:[{type:'text',text:'### Result\n{"ok":true}\n### Page\nchrome-extension://example/?token=secret'}]});
  assert.deepEqual(result,{ok:true});
});
test('malformed and error responses fail closed',()=>{
  assert.throws(()=>parseToolResult({content:[]}));
  assert.throws(()=>parseToolResult({isError:true,content:[{type:'text',text:'### Error\nfailed'}]}));
});
test('errors redact token and connection URL',()=>{
  const b=new ExtensionBrowserBackend({});b.secret='unit-test-secret';
  const text=b.sanitize('unit-test-secret chrome-extension://id/connect?token=other');
  assert(!text.includes('unit-test-secret'));assert(!text.includes('token=other'));
});
test('seed/personal tabs are never adopted or closed',async()=>{
  let created=0;
  const context={pages:()=>[],newPage:async()=>{
    created++;
    const p={closed:false,isClosed(){return this.closed;},async close(){this.closed=true;},url:()=> 'about:blank',title:async()=>'',goto:async()=>{},bringToFront:async()=>{}};
    return p;
  }};
  const seed={context:()=>context,close(){throw new Error('seed must not be closed');}};
  assert.deepEqual(await extensionAction(seed,'/connect',{}),{activeIndex:-1,pages:[]});
  for (const action of ['/status','/open','/new-tab','/close']) {
    await assert.rejects(extensionAction(seed,action,{url:'about:blank',all:false}),/anchor unavailable/);
  }
  assert.equal(created,0);
});
test('window inventory recovers existing duplicate-URL tabs and excludes moved/personal tabs',async()=>{
  let inventory = [{tabId:11,active:true},{tabId:12,active:false}];
  const page = id => ({isClosed:()=>false,url:()=> 'https://example.com/same',title:async()=> 'same',evaluate:async()=>JSON.stringify({tabId:id}),bringToFront:async()=>{},close:async()=>{throw new Error('must not close during discovery');}});
  const a=page(11), b=page(12), personal=page(99);
  const anchor={url:()=> 'chrome-extension://mmlmfjhmonkocbjadbfplnigmagldckm/connect.html#jarvis-automation-anchor-v2',evaluate:async()=>JSON.stringify({tabs:inventory}),isClosed:()=>false};
  const context={pages:()=>[anchor,a,b,personal],__jarvisOwnedTabs:{pages:[],active:null,anchor}};
  const seed={context:()=>context};
  let result=await extensionAction(seed,'/tabs',{action:'list'});
  assert.deepEqual(result.pages.map(p=>p.tabId),[11,12]);
  assert.equal(result.activeIndex,0);
  // A tab moved out is removed on the next action; duplicate URLs never merge.
  inventory=[{tabId:12,active:true}];
  result=await extensionAction(seed,'/status',{});
  assert.deepEqual(result.pages.map(p=>p.tabId),[12]);
  assert.equal(result.activeIndex,0);
  // Reconnect loses in-memory ownership, but the same Chrome inventory restores it.
  delete context.__jarvisOwnedTabs;
  result=await extensionAction(seed,'/tabs',{action:'list'});
  assert.deepEqual(result.pages.map(p=>p.tabId),[12]);
  inventory=[];
  assert.deepEqual(await extensionAction(seed,'/status',{}),{activeIndex:-1,pages:[]});
});
test('failed inventory discovery does not create, navigate, or close tabs',async()=>{
  const anchor={isClosed:()=>false,url:()=> 'chrome-extension://mmlmfjhmonkocbjadbfplnigmagldckm/connect.html#jarvis-automation-anchor-v2',evaluate:async()=>{throw new Error('Connection anchor identity mismatch');}};
  const context={pages:()=>[anchor],__jarvisOwnedTabs:{pages:[],active:null,anchor},newPage:()=>{throw new Error('must not create');}};
  await assert.rejects(extensionAction({context:()=>context},'/open',{url:'about:blank'}),/anchor identity/);
});
test('silent MCP context replacement restores IDs before creating or navigating tabs',async()=>{
  let nextId=10;
  const pages=[];
  const anchor={isClosed:()=>false,url:()=> 'chrome-extension://mmlmfjhmonkocbjadbfplnigmagldckm/connect.html#jarvis-automation-anchor-v2',
    evaluate:async()=>JSON.stringify({tabs:pages.map(p=>({tabId:p.id,active:false}))})};
  const context={pages:()=>[anchor,...pages],newPage:async()=>{
    const id=nextId++;
    const p={id,isClosed:()=>false,url:()=> 'about:blank',title:async()=>'',
      evaluate:async()=>JSON.stringify({tabId:id}),bringToFront:async()=>{},goto:async()=>{}};
    pages.push(p);return p;
  }};
  const seed={context:()=>context};
  for (let i=0;i<3;i++) {
    delete context.__jarvisOwnedTabs; // no daemon reset or prepare-anchor call
    const opened=await extensionAction(seed,'/new-tab',{});
    assert.equal(opened.tabId,10+i);
    delete context.__jarvisOwnedTabs; // replacement between routing sub-actions
    const result=await extensionAction(seed,'/open',{url:'about:blank',targetTabId:opened.tabId});
    assert.equal(result.tabId,opened.tabId);
  }
  delete context.__jarvisOwnedTabs;
  assert.deepEqual((await extensionAction(seed,'/status',{})).pages.map(p=>p.tabId),[10,11,12]);
});
test('unsafe navigation is rejected before a tab is created',async()=>{
  const anchor={isClosed:()=>false,url:()=> 'chrome-extension://mmlmfjhmonkocbjadbfplnigmagldckm/connect.html#jarvis-automation-anchor-v2',evaluate:async()=>JSON.stringify({tabs:[]})};
  const seed={context:()=>({pages:()=>[anchor],newPage(){throw new Error('unexpected creation');}})};
  await assert.rejects(extensionAction(seed,'/open',{url:'javascript:alert(1)'}),/Only HTTP/);
});
test('dialogs are dismissed once per context so they cannot freeze a tab',async()=>{
  const anchor={isClosed:()=>false,url:()=> 'chrome-extension://mmlmfjhmonkocbjadbfplnigmagldckm/connect.html#jarvis-automation-anchor-v2',evaluate:async()=>JSON.stringify({tabs:[]})};
  const listeners=[];
  const context={pages:()=>[anchor],on:(ev,fn)=>listeners.push([ev,fn])};
  const seed={context:()=>context};
  await extensionAction(seed,'/tabs',{action:'list'});
  await extensionAction(seed,'/tabs',{action:'list'});
  assert.deepEqual(listeners.map(l=>l[0]),['dialog']);
  let dismissed=0, accepted=0;
  listeners[0][1]({type:()=> 'alert',message:()=> 'Please attach a resume',dismiss:async()=>{dismissed++;},accept:async()=>{accepted++;}});
  assert.equal(dismissed,1); assert.equal(accepted,0);
  assert.equal(context.__jarvisDialogs[0].message,'Please attach a resume');
});
test('new tabs are created in the background and selected in-window before navigation',async()=>{
  // A foreground-created tab switched macOS Spaces when Chrome was frontmost (2026-12-20).
  const bundle=readFileSync(createRequire(import.meta.url).resolve('playwright-core/lib/coreBundle'),'utf8');
  assert(bundle.includes('// JARVIS_BACKGROUND_TABS_V3'),'run npm install (postinstall patch) in 50-browser');
  assert(bundle.includes('"chrome.tabs.create", [{ url: url3, active: false, windowId }]'));
  assert(!bundle.includes('"chrome.tabs.create", [{ url: url3, active: true, windowId }]'));
  assert.match(readFileSync(new URL('./extension-browser-backend.mjs',import.meta.url),'utf8'),/\['JARVIS_BACKGROUND_TABS_V3',/);
  const calls=[], pages=[];
  const anchor={isClosed:()=>false,url:()=> 'chrome-extension://mmlmfjhmonkocbjadbfplnigmagldckm/connect.html#jarvis-automation-anchor-v2',
    evaluate:async()=>JSON.stringify({tabs:pages.map(p=>({tabId:p.id,active:false}))})};
  const context={pages:()=>[anchor,...pages],newPage:async()=>{
    const p={id:40,isClosed:()=>false,url:()=> 'about:blank',title:async()=>'',evaluate:async()=>JSON.stringify({tabId:40}),
      bringToFront:async()=>calls.push('select'),goto:async url=>calls.push('goto '+url)};
    pages.push(p);return p;
  }};
  const seed={context:()=>context};
  const opened=await extensionAction(seed,'/new-tab',{});
  assert.equal(opened.tabId,40);
  assert.deepEqual(calls,[],'creation alone must not select or navigate');
  await extensionAction(seed,'/open',{url:'https://example.com',targetTabId:40});
  assert.deepEqual(calls,['select','goto https://example.com']);
});
