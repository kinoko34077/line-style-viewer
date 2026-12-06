'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'..','editor.js'),'utf8');

function creator(){
 const handlers=new Map(),controls={},timers=[];
 function el(id){
  const e={innerHTML:'',value:'',dataset:{},disabled:false,scrollTop:0,scrollHeight:100,clientHeight:100,
   textContent:'',hidden:false,addEventListener(type,fn){handlers.set(id+':'+type,fn)}};
  controls[id]=e;return e;
 }
 for(const id of ['chatContainer','participantList','composeSpeaker','selfSelector','chatModeSelector','sourceStatus','editorErrorToast'])
  el(id);
 const doc={activeElement:null,body:{classList:{add(){},remove(){}}},getElementById(id){return controls[id]||null},
  addEventListener(){}};
 const context={document:doc,window:{addEventListener(type,fn){handlers.set('window:'+type,fn)}},console,crypto:{randomUUID:()=>String(++creator.counter).padStart(4,'0')},
  localStorage:{getItem:()=>null,setItem(){}},indexedDB:null,
  setTimeout:fn=>{timers.push(fn);return timers.length},clearTimeout(){},confirm:()=>true};
 vm.createContext(context);
 vm.runInContext(source,context,{filename:'editor.js'});
 function project(){return context.window.talkEditor.getProject();}
 function replace(data){context.window.talkEditor.replaceProject(data);}
 return {context,controls,handlers,timers,project,replace,editor:context.window.talkEditor,
  remove(index){const target={closest(sel){return sel==='[data-delete-person-index]'?{dataset:{deletePersonIndex:String(index)}}:null;}};
   return handlers.get('participantList:click')({target});}};
}
creator.counter=0;
const speaker=(id,side,name)=>({id,type:'text',side,speaker:name,time:'12:00',content:id,previousType:'text'});
function base(){
 return {version:1,title:'設定名',self:'Alice',mode:'direct',theme:'normal',scale:120,
  participants:[{name:'Alice',avatar:''},{name:'Bob',avatar:''},{name:'Guest',avatar:''}],
  items:[speaker('aaa','me','Alice'),speaker('bbb','you','Bob')]};
}
test('new extra participant can be removed without changing existing messages; undo/redo work',()=>{
 const v=creator();v.replace(base());
 assert.match(v.controls.participantList.innerHTML,/data-delete-person-index="2"/);
 assert.doesNotMatch(v.controls.participantList.innerHTML,/data-delete-person-index="0"/);
 v.remove(2);
 assert.deepEqual(Array.from(v.project().participants,p=>p.name),['Alice','Bob']);
 assert.deepEqual(Array.from(v.project().items,i=>i.speaker),['Alice','Bob']);
 v.editor.undo();assert.equal(v.project().participants.length,3);
 v.editor.redo();assert.equal(v.project().participants.length,2);
});
test('deleting a referenced speaker requires consent and remaps, never deletes chat content',()=>{
 const v=creator(),d=base();
 d.items.push(speaker('ccc','you','Guest'));
 d.items[2].previousSpeaker='Guest';
 v.replace(d);
 let asked='';
 v.context.confirm=(message)=>{asked=message;return false;};
 v.remove(2);
 assert.equal(v.project().participants.length,3);
 assert.match(asked,/1件.*Bob/);
 v.context.confirm=()=>true;
 v.remove(2);
 assert.equal(v.project().items.length,3);
 assert.equal(v.project().items[2].speaker,'Bob');
 assert.equal(v.project().items[2].previousSpeaker,'Bob');
 assert.equal(v.project().participants.length,2);
 v.replace(v.project());
 assert.equal(v.project().items[2].speaker,'Bob','JSON round trip');
});
test('no peer left after deletion: new incoming message creates explicit valid peer',()=>{
 const v=creator(),d=base();
 d.participants=[{name:'Alice',avatar:''},{name:'Guest',avatar:''}];
 d.items=[speaker('aaa','me','Alice')];
 v.replace(d);v.remove(1);
 assert.deepEqual(Array.from(v.project().participants,p=>p.name),['Alice']);
 v.editor.addItem('text','you','hello');
 assert.equal(v.project().items[1].speaker,'相手');
 assert.deepEqual(Array.from(v.project().participants,p=>p.name),['Alice','相手']);
});
test('side and speaker stay coherent for restored and edited projects',()=>{
 const v=creator(),d=base();
 d.items.push({...speaker('ddd','you','Alice'),previousSpeaker:'Guest'});
 d.items.push({...speaker('eee','me','Bob')});
 d.items.push({...speaker('fff','system','Bob'),type:'system'});
 v.replace(d);
 const p=v.project();
 assert.equal(p.items[2].speaker,'Guest');
 assert.equal(p.items[3].speaker,'Alice');
 assert.equal(p.items[3].previousSpeaker,'Bob');
 assert.equal(p.items[4].speaker,'');
 v.editor.setIdentityAndMode('Bob','group');
 const updated=v.project();
 assert.equal(updated.self,'Bob');
 assert.equal(updated.items[1].side,'me');
 assert.equal(updated.items[1].speaker,'Bob');
 assert.equal(updated.items[0].side,'you');
 assert.equal(updated.items[0].speaker,'Alice');
 assert.match(v.controls.selfSelector.innerHTML,/<option value="Bob">Bob<\/option>/);
});
test('duplicate participant names in saved JSON collapse to one identity',()=>{
 const v=creator(),d=base();d.participants.push({name:'Bob',avatar:''});
 v.replace(d);
 assert.deepEqual(Array.from(v.project().participants,p=>p.name),['Alice','Bob','Guest']);
});

test('renaming a participant updates remembered peer as well as visible speaker',()=>{
 const v=creator(),d=base();
 d.items[1].previousSpeaker='Bob';v.replace(d);
 const input={value:'ボブ',dataset:{personIndex:'1'},matches(sel){return sel==='[data-person-index]';}};
 v.handlers.get('participantList:change')({target:input});
 assert.equal(v.project().items[1].speaker,'ボブ');
 assert.equal(v.project().items[1].previousSpeaker,'ボブ');
 assert.match(v.controls.participantList.innerHTML,/ボブ/);
});

// #47: last edit pending a debounce/IndexedDB commit is not a completed save.
// The native beforeunload prompt is best effort (some mobile browsers ignore it).
function unloadProbe(v){
 const event={prevented:false,returnValue:null,preventDefault(){this.prevented=true;}};
 v.handlers.get('window:beforeunload')(event);
 return event;
}
test('beforeunload is silent for a clean project, warns during an unsaved edit, clears after fallback is acknowledged',async()=>{
 const v=creator();
 assert.equal(unloadProbe(v).prevented,false);
 v.editor.addItem('text','me','Pending write');
 assert.equal(unloadProbe(v).prevented,true);
 assert.equal(unloadProbe(v).returnValue,'');
 await v.timers.at(-1)(); // fake IndexedDB unavailable, localStorage fallback succeeds
 assert.equal(unloadProbe(v).prevented,false);
});
test('pending inline typing warns even before editor debounce converts it into a document mutation',()=>{
 const v=creator();
 const inline={matches:()=>true,isConnected:true};
 v.handlers.get('chatContainer:input')({target:inline});
 assert.equal(unloadProbe(v).prevented,true);
});
test('when both cache writes fail, unsaved warning remains active',async()=>{
 const v=creator();
 v.context.localStorage.setItem=()=>{throw Error('QuotaExceededError');};
 v.editor.addItem('text','me','No durable storage');
 await v.timers.at(-1)();
 assert.equal(unloadProbe(v).prevented,true);
 assert.match(v.controls.editorErrorToast.textContent,/自動保存ができません/);
});

test('normalization registers a newly encountered speaker once and reuses the preferred peer',()=>{
 const v=creator(),d=base();
 d.participants=[{name:'Alice',avatar:''}];
 d.items=[speaker('aaa','you','Alice'),speaker('bbb','you','相手'),speaker('ccc','you','New'),
  {...speaker('ddd','you','Alice'),previousSpeaker:'New'},speaker('eee','you','New'),
  {...speaker('fff','you',''),previousSpeaker:'New'}];
 v.replace(d);
 const p=v.project();
 assert.deepEqual(Array.from(p.participants,p=>p.name),['Alice','相手','New']);
 assert.deepEqual(Array.from(p.items,i=>i.speaker),['相手','相手','New','New','New','New']);
 v.replace(p);
 assert.deepEqual(Array.from(v.project().participants,p=>p.name),['Alice','相手','New']);
});
test('normalization keeps the participant cap and preserves unlisted speaker text',()=>{
 const v=creator(),d=base();
 d.participants=[{name:'Alice',avatar:''},...Array.from({length:148},(_,i)=>({name:'P'+i,avatar:''}))];
 d.items=[speaker('aaa','you','New'),speaker('bbb','you','Other'),speaker('ccc','you','New'),
  {...speaker('ddd','you','Alice'),previousSpeaker:'New'},speaker('eee','you','')];
 v.replace(d);
 const p=v.project();
 assert.equal(p.participants.length,150);
 assert.equal(p.participants.at(-1).name,'New');
 assert.equal(p.participants.some(p=>p.name==='Other'),false);
 assert.deepEqual(Array.from(p.items,i=>i.speaker),['New','Other','New','New','']);
});
