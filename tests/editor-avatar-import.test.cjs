'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const root=path.join(__dirname,'..');
const script=fs.readFileSync(path.join(root,'script.js'),'utf8');
const editor=fs.readFileSync(path.join(root,'editor.js'),'utf8');
const PNG='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aW5sAAAAASUVORK5CYII=';
const GIF='data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7';
function creator(){
 const handlers=new Map(),controls={},timers=[];
 for(const id of ['fileInput','chatContainer','participantList','composeSpeaker','selfSelector','chatModeSelector','sourceStatus','editorErrorToast']){
  controls[id]={innerHTML:'',value:'',dataset:{},disabled:false,scrollTop:0,scrollHeight:100,clientHeight:100,textContent:'',hidden:false,addEventListener(type,fn){handlers.set(id+':'+type,fn)}};
 }
 const doc={activeElement:null,documentElement:{style:{setProperty(){}},dataset:{}},body:{classList:{add(){},remove(){}}},getElementById(id){return controls[id]||null},addEventListener(){}};
 let counter=0;
 const context={document:doc,window:{addEventListener(type,fn){handlers.set('window:'+type,fn)}},console,crypto:{randomUUID:()=>String(++counter).padStart(4,'0')},localStorage:{getItem:()=>null,setItem(){}},indexedDB:null,setTimeout:fn=>{timers.push(fn);return timers.length},clearTimeout(){},confirm:()=>true};
 vm.createContext(context);
 vm.runInContext(script,context,{filename:'script.js'});
 vm.runInContext(editor,context,{filename:'editor.js'});
 return {context,controls,editor:context.window.talkEditor};
}
function load(v,declarations,names=['Alice','Bob']){
 const input=[...declarations,...names.map((name,i)=>'12:'+String(i).padStart(2,'0')+'\t'+name+'\tmessage '+i)].join('\n');
 const parsed=v.context.parseText(v.context.parseMultiline(input));
 const raw=JSON.stringify(parsed);
 v.editor.loadParsed(parsed,'Alice','group');
 assert.equal(JSON.stringify(parsed),raw,'parser metadata remains unchanged');
 return {p:v.editor.getProject(),parsed};
}
const avatars=p=>Object.fromEntries(p.participants.map(x=>[x.name,x.avatar]));
test('fixed public talkEditor API shape and original imports preserve speakers and messages',()=>{
 const v=creator(),{p}=load(v,[]);
 assert.deepEqual(Object.keys(v.editor).sort(),['addItem','exportProject','exportTxt','getProject','importProject','loadParsed','redo','render','replaceProject','setIdentityAndMode','undo'].sort());
 assert.deepEqual(Array.from(p.participants,x=>x.name),['Alice','Bob']);
 assert.deepEqual(Array.from(p.items,x=>[x.speaker,x.side,x.content]),[['Alice','me','message 0'],['Bob','you','message 1']]);
});
test('existing fallback rejects remote, SVG, malformed data and permits exact safe name/default priority',()=>{
 const v=creator();
 for(const x of ['https://example.invalid/a.png','//example.invalid/a.png','data:image/svg+xml;base64,AAAA','data:image/png;base64,%%%','../bad.png','a%2Fb.png']) assert.equal(v.context.safeIconSource(x),'');
 assert.equal(v.context.safeIconSource(PNG),PNG);
 assert.equal(v.context.safeIconSource('./default/default-icon.png'),'./default/default-icon.png');
});
test('editor import keeps named raster data unchanged, preserves JSON shape and renders the incoming icon',()=>{
 const v=creator(),{p,parsed}=load(v,['# icon: Alice='+GIF,'# icon: Bob='+PNG]);
 assert.deepEqual(avatars(p),{Alice:GIF,Bob:PNG});
 assert.equal(parsed.meta.icons.Bob,PNG);
 assert.ok(v.controls.chatContainer.innerHTML.includes('src="'+PNG+'"'));
 v.editor.replaceProject(JSON.parse(JSON.stringify(p)));
 assert.deepEqual(avatars(v.editor.getProject()),{Alice:GIF,Bob:PNG});
 v.editor.addItem('text','me','new');
 v.editor.undo();
 assert.deepEqual(avatars(v.editor.getProject()),{Alice:GIF,Bob:PNG});
 v.editor.redo();
 assert.deepEqual(avatars(v.editor.getProject()),{Alice:GIF,Bob:PNG});
});
test('editor import without safe default discards remote, relative, SVG, malformed and control data',()=>{
 const v=creator(),bad={'Remote':'https://example.invalid/image.png','Protocol':'//example.invalid/image.png','Local':'./default/default-icon.png','SVG':'data:image/svg+xml;base64,AAAA','Malformed':'data:image/png;base64,%%%','Traversal':'../unsafe.png','Encoded':'a%2Fb.png'};
 const {p,parsed}=load(v,Object.entries(bad).map(([n,x])=>'# icon: '+n+'='+x),['Alice',...Object.keys(bad)]);
 assert.deepEqual(avatars(p),Object.fromEntries(['Alice',...Object.keys(bad)].map(n=>[n,''])));
 assert.equal(parsed.meta.icons.Remote,bad.Remote);
 assert.doesNotMatch(v.controls.chatContainer.innerHTML,/src="(?:https?:|\/\/|data:image\/svg)/);
});
test('editor uses existing name-before-default choice followed by data-only schema admission',()=>{
 const v=creator(),{p,parsed}=load(v,['# icon: '+GIF,'# icon: Named='+PNG,'# icon: Invalid=https://example.invalid/image.png','# icon: Local=./default/default-icon.png'],['Alice','Named','Invalid','Local','Missing']);
 // Existing fallback contract selects valid explicit source first. A selected
 // relative source cannot be persisted by the existing editor data-only schema.
 assert.equal(parsed.meta.icons.default,GIF);assert.equal(parsed.meta.icons.Named,PNG);
 assert.deepEqual(avatars(p),{Alice:GIF,Named:PNG,Invalid:GIF,Local:'',Missing:GIF});
});
test('editor does not assign default avatar to an invented peer placeholder',()=>{
 const v=creator(),{p,parsed}=load(v,['# icon: '+GIF],['Alice']);
 assert.equal(parsed.meta.icons.default,GIF);
 assert.deepEqual(avatars(p),{Alice:GIF,'相手':''});
});
