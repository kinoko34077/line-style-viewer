const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ROOT = path.resolve(__dirname, '..');
const {createLineTxt} = require('../txt-export.js');
function load() {
  const chat = {innerHTML: ''};
  const ctx = {document: {getElementById(id) {
    if (id==='fileInput') return {addEventListener() {}};
    if (id==='chatContainer') return chat;
    return null;
  }}, console};
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(ROOT,'script.js'),'utf8'),ctx);
  return {ctx,chat};
}
const parse = (ctx, rows) => ctx.parseText(ctx.parseMultiline(rows.join('\n'))).items;
const normalize = x=>JSON.parse(JSON.stringify(x));

test('square-bracketed missed calls and durations are exact call records',()=>{
 const {ctx,chat}=load();
 const rows=[
  '12:00\tA\t[不在着信]',
  '12:01\tB\t[不在着信(ビデオ通話)]',
  '12:02\tA\t[通話時間 00:15]',
  '12:03\tA\t[音声通話時間: 01:02:03]',
  '12:04\tA\t[ビデオ通話時間 00:42]'
 ];
 const items=parse(ctx,rows);
 assert.deepEqual(normalize(items.map(x=>x.type)),['call','call','call','call','call']);
 assert.deepEqual(normalize(items.map(x=>x.callKind)),['missed','missed','duration','duration','duration']);
 assert.ok(items.every(x=>x.entryKind==='call'));
 items.forEach((x,i)=>assert.equal(x.content,rows[i].split('\t')[2]));
 ctx.renderChat({items,meta:{user:'A',icons:{},title:'テスト'}});
 assert.equal((chat.innerHTML.match(/class="call-card"/g)||[]).length,5);
 assert.match(chat.innerHTML,/call-duration/);
});

test('known media and unknown brackets are distinct from ordinary text',()=>{
 const {ctx,chat}=load();
 const items=parse(ctx,[
 '12:00\tA\t[写真]','12:01\tA\t[動画]','12:02\tA\t[ファイル]',
 '12:03\tA\t[スタンプ]','12:04\tA\t[photo.jpg]',
 '12:05\tA\t[audio.wav]','12:06\tA\t[任意のイベント]',
 '12:07\tA\t<IMG onerror=alert(1)>','12:08\tA\t話題は[任意]だ',
 '12:09\tA\t[閉じ忘れ'
 ]);
 assert.deepEqual(normalize(items.map(x=>x.entryKind??'text')),[
 'media','media','media','media','media','media','annotation','text','text','text']);
 assert.equal(items[6].type,'text');
 ctx.renderChat({items,meta:{user:'A',icons:{},title:'確認'}});
 assert.match(chat.innerHTML,/bracket-notice/);
 assert.match(chat.innerHTML,/\[任意のイベント\]/);
 assert.match(chat.innerHTML,/&lt;IMG onerror=alert\(1\)&gt;/);
 assert.doesNotMatch(chat.innerHTML,/<IMG onerror/);
});
test('bracket path resembling external URL cannot create remote src',()=>{
 const {ctx,chat}=load();
 const items=parse(ctx,['12:00\tA\t[https://example.org/track.png]']);
 ctx.renderChat({items,meta:{user:'A',icons:{},title:'テスト'}});
 assert.doesNotMatch(chat.innerHTML,/src="https:\/\/example\.org/);
 assert.equal(items[0].entryKind,'media');
});
test('special center-side entry survives TXT export and parser roundtrip',()=>{
 const {ctx}=load();
 const contents=['[不在着信]','[通話時間 00:15]','[任意のイベント]','[ファイル]'];
 const kinds=['call','call','text','attachment'];
 const attrs=['call','call','annotation','media'];
 const doc={version:1,self:'自分',title:'テスト',participants:[{name:'自分'},{name:'相手'}],
   items:contents.map((content,i)=>({id:'id-'+i,type:kinds[i],side:'system',time:'12:0'+i,
     content,entryKind:attrs[i],callKind:i===0?'missed':i===1?'duration':'',speaker:''}))};
 const serialized=createLineTxt(doc,new Date(2026,9,20,12,30));
 const items=normalize(parse(ctx,serialized.split('\n')));
 assert.equal(items.length,4);
 assert.deepEqual(items.map(x=>x.side),['system','system','system','system']);
 assert.deepEqual(normalize(items.map(x=>x.type)),kinds);
 assert.deepEqual(items.map(x=>x.content),contents);
 assert.deepEqual(items.map(x=>x.entryKind),attrs);
});

test('upper-case bracketed video extensions render a video rather than an empty bubble',()=>{
 const {ctx,chat}=load();
 const items=parse(ctx,[
   '12:00\tA\t[CLIP.MP4]',
   '12:01\tB\t[a.WEBM]',
   '12:02\tA\t[PHOTO.JPG]'
 ]);
 assert.deepEqual(normalize(items.map(x=>x.entryKind)),['media','media','media']);
 ctx.renderChat({items,meta:{user:'A',icons:{},title:'上位互換'}});
 const html=chat.innerHTML;
 assert.match(html,/<video src="CLIP\.MP4" controls>/);
 assert.match(html,/<video src="a\.WEBM" controls>/);
 assert.match(html,/<img src="PHOTO\.JPG"/);
 assert.equal((html.match(/<video /g)||[]).length,2);
 assert.doesNotMatch(html,/<div class="balloon"><\/div>/);
});

test('explicit legacy call type retains card identity with provider-specific text',()=>{
 const {ctx,chat}=load();
 assert.deepEqual(normalize(ctx.classifyEntry('独自形式の通話履歴','call')),
   {entryKind:'call',callKind:''});
 assert.deepEqual(normalize(ctx.classifyEntry('独自形式の通話履歴','text')),
   {entryKind:'text',callKind:''});
 const item={type:'call',name:'A',time:'12:00',content:'独自形式の通話履歴',entryKind:'call',callKind:''};
 ctx.renderChat({items:[item],meta:{user:'A',icons:{},title:'旧データ'}});
 assert.match(chat.innerHTML,/class="call-card"/);
 assert.match(chat.innerHTML,/独自形式の通話履歴/);
});

test('editor import classifies each row once and stops auto group detection at the third speaker',()=>{
 const {ctx,chat}=load();
 chat.addEventListener=()=>{};
 ctx.document.documentElement={style:{setProperty(){}},dataset:{}};
 ctx.document.addEventListener=()=>{};
 ctx.window={};
 ctx.setTimeout=()=>0;
 ctx.clearTimeout=()=>{};
 // Use the real classifier and editor, recording calls without replacing
 // their behavior. Persistence timers are not under test in this VM.
 vm.runInContext(`
   const originalClassifier=classifyEntry;
   let classifications=0, groupAdds=0, measureGroup=false;
   classifyEntry=(...args)=>{classifications++;return originalClassifier(...args);};
   const originalSetAdd=Set.prototype.add;
   Set.prototype.add=function(value){
     if(measureGroup)groupAdds++;
     return originalSetAdd.call(this,value);
   };
 `,ctx);
 vm.runInContext(fs.readFileSync(path.join(ROOT,'editor.js'),'utf8'),ctx);
 const editor=ctx.window.talkEditor;
 const items=[
  {id:'id-0',type:'date',side:'system',speaker:'',content:'2026/12/04(金)'},
  {id:'id-1',type:'text',side:'me',speaker:'A',content:'ordinary'},
  {id:'id-2',type:'call',side:'you',speaker:'B',content:'独自形式の通話履歴'},
  {id:'id-3',type:'text',side:'you',speaker:'C',content:'[任意のイベント]'},
  {id:'id-4',type:'text',side:'you',speaker:'B',content:'plain',media:{
    data:'data:image/png;base64,AA==',mime:'image/png',name:'sample.png'}},
  {id:'id-5',type:'date',side:'system',speaker:'',content:'[写真]'},
  ...Array.from({length:2994},(_,i)=>({id:'tail-'+i,type:'text',side:'you',
    speaker:'B',content:'message',time:'12:00'}))
 ];
 editor.replaceProject({version:1,title:'test',self:'A',mode:'auto',
   participants:[{name:'A'},{name:'B'},{name:'C'}],items});
 assert.equal(vm.runInContext('classifications',ctx),3000);
 const result=normalize(editor.getProject());
 assert.equal(result.items.length,3000);
 assert.deepEqual(result.items.slice(0,6).map(i=>[i.type,i.entryKind,i.callKind]),[
   ['date','text',''],['text','text',''],['call','call',''],
   ['text','annotation',''],['attachment','media',''],['date','media','']
 ]);
 assert.match(chat.innerHTML,/class="sender-name"/);
 function renderAdds(){
   vm.runInContext('groupAdds=0;measureGroup=true',ctx);
   try{editor.render();return vm.runInContext('groupAdds',ctx);}
   finally{vm.runInContext('measureGroup=false',ctx);}
 }
 assert.equal(renderAdds(),3);
 editor.setIdentityAndMode('A','direct');
 assert.equal(renderAdds(),0);
 assert.doesNotMatch(chat.innerHTML,/class="sender-name"/);
 editor.setIdentityAndMode('A','group');
 assert.equal(renderAdds(),0);
 assert.match(chat.innerHTML,/class="sender-name"/);
 // Only two nonempty non-system speakers: auto remains direct.
 editor.replaceProject({...result,mode:'auto',items:result.items.filter(i=>i.speaker!=='C')});
 assert.doesNotMatch(chat.innerHTML,/class="sender-name"/);
});
