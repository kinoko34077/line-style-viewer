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
test('standalone editor without optional parser helper retains blank imported avatars',()=>{
 const v=creator();
 const png='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aW5sAAAAASUVORK5CYII=';
 const parsed={meta:{user:'Alice',icons:{Alice:png,default:png}},items:[{name:'Alice',type:'text',content:'one',time:'12:00'}]};
 const original=JSON.stringify(parsed);
 v.editor.loadParsed(parsed,'Alice','direct');
 const p=v.project();
 assert.deepEqual(Array.from(p.participants,x=>[x.name,x.avatar]),[['Alice',''],['相手','']]);
 assert.equal(JSON.stringify(parsed),original);
 assert.equal(p.items[0].speaker,'Alice');
 assert.equal(p.items[0].content,'one');
 assert.deepEqual(Object.keys(v.editor).sort(),['addItem','exportProject','exportTxt','getProject','importProject','loadParsed','redo','render','replaceProject','setIdentityAndMode','undo'].sort());
});
