#!/usr/bin/env python3
"""Proof of offline LINE chat creation, editing, media, drag and browser cache."""
import base64,json,threading,atexit,time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
OUT=Path("visual-editor-result");OUT.mkdir(exist_ok=True)
PNG=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScL/nwAAAABJRU5ErkJggg==")
class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args): pass

def project(page):
    return page.evaluate("window.talkEditor.getProject()")
def keyboard_reorder(browser,url):
    context=browser.new_context(viewport={"width":390,"height":844})
    page=context.new_page()
    page.goto(url,wait_until="load")
    page.wait_for_function("!!window.talkEditor")
    page.evaluate("""() => window.talkEditor.replaceProject({
      version:1,title:'Keyboard',self:'自分',mode:'direct',participants:[{name:'自分'},{name:'相手'}],
      items:[{id:'row-aaa',type:'text',side:'you',speaker:'相手',content:'A',time:'12:00'},
             {id:'row-bbb',type:'text',side:'me',speaker:'自分',content:'B',time:'12:01'},
             {id:'row-ccc',type:'date',side:'system',content:'2026/12/29(火)'}]
    })""")
    row=lambda id:page.locator(f'[data-entry-id="{id}"]')
    ids=lambda:[i["id"] for i in project(page)["items"]]
    focused=lambda:page.evaluate("document.activeElement.dataset.entryId")
    assert page.locator('.editable-entry[tabindex="0"]').count()==1
    row('row-aaa').focus()
    page.keyboard.press('ArrowDown');assert focused()=='row-bbb'
    page.keyboard.press('Shift+ArrowUp')
    assert ids()==['row-bbb','row-aaa','row-ccc'] and focused()=='row-bbb'
    page.keyboard.press('Shift+ArrowUp') # no-op at top
    page.keyboard.press('Control+z')
    assert ids()==['row-aaa','row-bbb','row-ccc'] and focused()=='row-bbb'
    page.keyboard.press('Control+Shift+z')
    assert ids()==['row-bbb','row-aaa','row-ccc'] and focused()=='row-bbb'
    row('row-aaa').focus()
    page.keyboard.press('Shift+ArrowRight')
    it=project(page)['items'][1]
    assert it['side']=='me' and it['type']=='text' and it['speaker']=='自分'
    page.keyboard.press('Control+z')
    assert project(page)['items'][1]['side']=='you' and focused()=='row-aaa'
    page.keyboard.press('Shift+Space')
    it=project(page)['items'][1]
    assert it['side']=='system' and it['type']=='system' and it['previousSpeaker']=='相手'
    page.keyboard.press('Shift+ArrowLeft')
    it=project(page)['items'][1]
    assert it['side']=='you' and it['type']=='text' and it['speaker']=='相手'
    assert page.locator('#entryMoveStatus').inner_text()
    # Focusout can replace the intended target. Keyboard movement must start
    # from the currently attached row, not the stale DOM node.
    row('row-bbb').locator('[data-edit-body]').dblclick()
    page.locator('[data-edit-body="row-bbb"]').fill('B edit')
    row('row-aaa').focus()
    page.wait_for_function("document.activeElement.dataset.entryId==='row-aaa'")
    assert project(page)['items'][0]['content']=='B edit'
    page.keyboard.press('Shift+ArrowDown')
    assert ids()==['row-bbb','row-ccc','row-aaa'] and focused()=='row-aaa'
    assert project(page)['items'][1]['type']=='date'
    # Require the existing CAS pair and completed read transaction, plus the
    # app's save acknowledgement (not only the raw request success).
    expected=project(page)
    page.wait_for_function("""async expected => {
      const db=await new Promise((ok,fail)=>{const r=indexedDB.open('line-style-editor-cache',1);r.onsuccess=()=>ok(r.result);r.onerror=()=>fail(r.error)});
      try{return await new Promise((ok,fail)=>{
        const t=db.transaction('document','readonly'),s=t.objectStore('document');
        const a=s.get('active'),p=s.get('active-protected'),r=s.get('active-revision');
        t.oncomplete=()=>ok(!!a.result&&a.result===p.result&&!!r.result&&JSON.stringify(JSON.parse(a.result))===JSON.stringify(expected));
        t.onabort=()=>fail(t.error);
      })}finally{db.close()}
    }""",arg=expected)
    page.wait_for_function("""() => document.querySelector('#sourceStatus').textContent==='ブラウザ内に自動保存しました' &&
      window.dispatchEvent(new Event('beforeunload',{cancelable:true}))""")
    try:
        page.reload(wait_until='load')
        page.wait_for_function("window.talkEditor?.getProject().items.length===3")
    except Exception:
        print("KEYBOARD_RELOAD_DIAGNOSTICS",page.evaluate("""async () => {
          const names=(await indexedDB.databases()).map(d=>d.name);
          const info={itemCount:window.talkEditor?.getProject().items.length,
            status:document.querySelector('#sourceStatus')?.textContent,databases:names};
          if(!names.includes('line-style-editor-cache'))return info;
          const db=await new Promise((ok,fail)=>{const r=indexedDB.open('line-style-editor-cache',1);r.onsuccess=()=>ok(r.result);r.onerror=()=>fail(r.error)});
          try{return await new Promise((ok,fail)=>{
            const t=db.transaction('document','readonly'),s=t.objectStore('document');
            const a=s.get('active'),p=s.get('active-protected'),r=s.get('active-revision');
            t.oncomplete=()=>ok({...info,activeCount:a.result?JSON.parse(a.result).items.length:null,pairEqual:a.result===p.result,revision:!!r.result});
            t.onabort=()=>fail(t.error);
          })}finally{db.close()}
        }"""),flush=True)
        raise
    assert ids()==['row-bbb','row-ccc','row-aaa']
    assert project(page)==expected
    # Legacy side normalization is part of pointer semantics even when a
    # drag stays in the same zone and at the same index.
    page.evaluate("""() => window.talkEditor.replaceProject({
      version:1,title:'Pointer edge',self:'自分',mode:'direct',participants:[{name:'自分'},{name:'相手'}],
      items:[{id:'row-blank',type:'text',side:'you',speaker:'',content:'Blank peer',time:'12:00'},
             {id:'row-center',type:'text',side:'system',speaker:'',content:'Center text',time:'12:01'}]
    })""")
    assert project(page)['items'][0]['speaker']==''
    def same_zone_drag(id, fraction):
        # Same native handler as actual mouse drag; hold Y to keep position.
        body=row(id).locator('[data-edit-body]')
        box=body.bounding_box();chat=page.locator('#chatContainer').bounding_box()
        x,y=box['x']+box['width']/2,box['y']+box['height']/2
        page.mouse.move(x,y);page.mouse.down()
        page.mouse.move(chat['x']+chat['width']*fraction,y+1,steps=5)
        page.mouse.up()
    same_zone_drag('row-blank',.15)
    assert project(page)['items'][0]['speaker']=='相手'
    same_zone_drag('row-center',.55)
    assert project(page)['items'][1]['type']=='system'
    context.close()
    print("KEYBOARD_REORDER_FOCUS_UNDO_PERSIST_PASS")

def fallback_icon_privacy(browser,url):
    # Exercise the actual TXT input when editor.js fails to load. Intercept
    # every non-app request: the test must never disclose any source URL.
    context=browser.new_context()
    try:
        page=context.new_page()
        external=[]
        from urllib.parse import urlsplit
        origin=urlsplit(url)
        def route_request(route):
            target=urlsplit(route.request.url)
            if (target.scheme,target.netloc)!=(origin.scheme,origin.netloc):
                external.append(route.request.url)
                route.abort()
            elif target.path.endswith('/editor.js'):
                route.abort()
            else:
                route.continue_()
        page.route("**/*",route_request)
        page.goto(url,wait_until="load")
        assert page.evaluate("typeof window.talkEditor==='undefined'")
        # The app already declares a web font; all baseline external requests
        # were intercepted and aborted. Only requests induced by TXT import
        # are in scope for this regression.
        external.clear()
        source=("# user: kino\n"
                "# icon: taro=https://example.test/icon.png?token=not-real\n"
                "# icon: hanako=./icon.svg\n"
                "22:09\tkino\tself\n22:10\ttaro\thello\n22:11\thanako\tlocal")
        page.set_input_files("#fileInput",{"name":"avatar-privacy.txt",
            "mimeType":"text/plain","buffer":source.encode()})
        icons=page.locator(".talk.you img.icon")
        icons.nth(1).wait_for()
        assert [icons.nth(i).get_attribute("src") for i in range(2)]==[
            "./default/default-icon.png","./icon.svg"]
        page.wait_for_function("Array.from(document.querySelectorAll('.talk.you img.icon')).every(i=>i.complete&&i.naturalWidth>0)")
        assert external==[],external
        print("FALLBACK_ICON_PRIVACY_PASS",flush=True)
    finally:
        context.close()

def main():
    # A file:// document can get an opaque/ephemeral Chromium origin on reload.
    # Serve the real app on a stable localhost origin as the persistence test does.
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(QuietHandler,directory=str(ROOT)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    atexit.register(server.server_close)
    atexit.register(server.shutdown)
    url=f"http://127.0.0.1:{server.server_port}/index.html"
    with sync_playwright() as p:
        browser=p.chromium.launch(args=["--no-sandbox","--disable-dev-shm-usage"])
        fallback_icon_privacy(browser,url)
        keyboard_reorder(browser,url)
        for width in [320,390,768]:
            context=browser.new_context(viewport={"width":width,"height":844},accept_downloads=True)
            page=context.new_page()
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(url,wait_until="load")
            page.wait_for_function("!!window.talkEditor")
            assert project(page)["items"]==[],("not initially blank",project(page))
            assert page.locator("#conversationTitle").inner_text()=="トーク"
            assert page.locator("#emptyImportButton").count()==1
            assert page.locator("[data-drag-handle]").count()==0
            page.locator("#composeInput").fill("新規テスト")
            page.click("#sendButton")
            assert len(project(page)["items"])==1
            assert project(page)["items"][0]["side"]=="me"
            page.click("#undoButton")
            assert len(project(page)["items"])==0
            page.click("#redoButton")
            assert len(project(page)["items"])==1
            assert page.locator(".delete-entry:visible").count()==0
            page.locator(".editable-entry .balloon").first.click()
            assert page.locator(".delete-entry:visible").count()==1
            delete_box=page.locator(".delete-entry:visible").bounding_box()
            bubble_box=page.locator(".editable-entry .balloon").first.bounding_box()
            assert bubble_box["x"]<=delete_box["x"]<=bubble_box["x"]+bubble_box["width"]+12
            assert delete_box["y"]<bubble_box["y"]+8
            edit=page.locator('[data-edit-body]').first
            assert edit.get_attribute("contenteditable")=="false"
            edit.dblclick()
            assert edit.get_attribute("contenteditable")=="true"
            edit.fill("編集済み <img src=x onerror=alert(1)>")
            edit.press("Tab")
            assert project(page)["items"][0]["content"]=="編集済み <img src=x onerror=alert(1)>"
            # Two touch taps should enter editing without any six-point handle.
            page.evaluate("""() => {
              const row=document.querySelector('.editable-entry');
              const target=row.querySelector('.inline-body');
              const r=target.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
              for(let n=0;n<2;n++){
                const send=type=>target.dispatchEvent(new PointerEvent(type,{
                  bubbles:true,pointerType:'touch',pointerId:77,button:0,
                  clientX:x,clientY:y
                }));
                send('pointerdown');send('pointerup');
              }
            }""")
            assert page.locator('[data-edit-body]').first.get_attribute("contenteditable")=="true"
            page.locator('[data-edit-body]').first.press("Tab")
            assert page.locator("#chatContainer img[src=x]").count()==0
            t=page.locator('[data-edit-time]').first
            assert t.get_attribute("readonly") is not None
            t.dblclick()
            t.fill("01:23");t.press("Tab")
            assert project(page)["items"][0]["time"]=="01:23"
            page.click("#addMenuToggle")
            page.click("#addIncomingButton")
            assert len(project(page)["items"])==2 and project(page)["items"][1]["side"]=="you"
            peer=page.locator('[data-edit-body]').last
            peer.dblclick()
            peer.fill("相手の発言");peer.press("Tab")
            page.click("#addMenuToggle")
            page.click("#addSystemButton")
            assert project(page)["items"][-1]["type"]=="system"
            page.click("#addMenuToggle")
            page.click("#addDateButton")
            assert project(page)["items"][-1]["type"]=="date"
            page.click("#addMenuToggle")
            page.click("#addMediaPlaceholderButton")
            placeholder=page.locator('[data-pick-media]').first
            assert placeholder.count()
            assert page.locator(".unassigned-image img").first.get_attribute("src")=="./default/default-photo.png"
            assert page.locator(".unassigned-image").first.inner_text().strip()==""
            assert page.locator(".unassigned-image").first.get_attribute("aria-label")=="画像を選択"
            # The LINE-style Photos/Videos menu lists missing media bindings.
            page.click("#menuToggle")
            page.click('[data-toggle-section="mediaGallery"]')
            assert page.locator("#unassignedGallery .gallery-tile").count()==1
            page.locator("#unassignedGallery .gallery-tile").first.click()
            page.set_input_files("#inlineMediaInput",{"name":"sample.png","mimeType":"image/png","buffer":PNG})
            page.click("#settingsClose")
            page.wait_for_function("window.talkEditor.getProject().items.some(i=>i.media && i.media.data)")
            assert page.locator(".bound-image img").count()==1
            # Missing stamps must show their ORIGINAL exclamation asset, not
            # the generic photo icon; no useless select-label occupies space.
            page.click("#addMenuToggle")
            page.click("#addStampPlaceholderButton")
            stamp=page.locator(".unassigned-stamp").last
            assert stamp.count()==1
            assert stamp.locator("img").get_attribute("src")=="./default/default-stamp.png"
            assert stamp.inner_text().strip()==""
            assert stamp.get_attribute("aria-label")=="スタンプを選択"
            stamp.click()
            page.set_input_files("#inlineMediaInput",{"name":"sticker.png","mimeType":"image/png","buffer":PNG})
            page.wait_for_function("""() => window.talkEditor.getProject().items.some(
                i => i.content==='[スタンプ]' && !!i.media?.data)""")
            assert page.locator(".bound-stamp img").count()==1
            assert next(i for i in project(page)["items"] if i["content"]=="[スタンプ]")["type"]=="attachment"
            # Unknown local file MIME must become a safe generic binary
            # download without executing HTML, script or embedded content.
            page.click("#addMenuToggle")
            page.click("#addFilePlaceholderButton")
            page.locator(".unassigned-media").last.click()
            page.set_input_files("#inlineMediaInput",{"name":"unknown.sh","mimeType":"application/x-sh","buffer":b"echo local"})
            page.wait_for_function("window.talkEditor.getProject().items.some(i=>i.media && i.media.name==='unknown.sh')")
            generic=[i for i in project(page)["items"] if i.get("media") and i["media"]["name"]=="unknown.sh"][0]
            assert generic["media"]["mime"]=="application/octet-stream"
            assert generic["media"]["data"].startswith("data:application/octet-stream;base64,")
            assert page.locator(".bound-file a[download='unknown.sh']").count()==1
            page.click("#menuToggle")
            page.click('[data-toggle-section="profileEditor"]')
            assert page.locator("#participantList .participant-row").count()==2
            page.locator('.participant-name').last.fill("登場人物")
            page.locator('.participant-name').last.press("Tab")
            assert project(page)["participants"][-1]["name"]=="登場人物"
            # User-added speakers are removable without deleting any chat history.
            page.click("#addParticipantButton")
            assert project(page)["participants"][-1]["name"]=="話者1"
            assert page.locator('[data-delete-person-index="2"]').count()==1
            page.locator('[data-delete-person-index="2"]').click()
            assert [p["name"] for p in project(page)["participants"]]==["自分","登場人物"]
            # A configured self name must win over legacy imported selection state.
            page.locator('.participant-name').first.fill("制作主")
            page.locator('.participant-name').first.press("Tab")
            assert project(page)["self"]=="制作主"
            assert all(i["speaker"]=="制作主" for i in project(page)["items"] if i["side"]=="me")
            page.evaluate("""() => {
                const mode=document.getElementById('chatModeSelector');
                mode.value='group';mode.dispatchEvent(new Event('change',{bubbles:true}));
                mode.value='direct';mode.dispatchEvent(new Event('change',{bubbles:true}));
            }""")
            assert project(page)["self"]=="制作主" and project(page)["mode"]=="direct"
            # Assign another local image to peer avatar.
            page.locator('[data-avatar-index="1"]').click()
            page.set_input_files("#inlineMediaInput",{"name":"avatar.png","mimeType":"image/png","buffer":PNG})
            page.wait_for_function("window.talkEditor.getProject().participants[1].avatar.startsWith('data:image/png')")
            page.locator("#titleInput").fill("制作中のトーク")
            page.locator("#titleInput").press("Tab")
            assert page.locator("#conversationTitle").inner_text()=="制作中のトーク"
            page.click('[data-toggle-section="editorSettings"]')
            # Settings need not appear on screen simultaneously to support export.
            with page.expect_download() as download:
                page.click("#exportProjectButton")
            exported=json.loads(Path(download.value.path()).read_text())
            assert exported["version"]==1 and exported["title"]=="制作中のトーク"
            assert any(i.get("media") and i["media"]["name"]=="sample.png" for i in exported["items"])
            assert any(i.get("media") and i["media"]["name"]=="unknown.sh" for i in exported["items"])
            # Native-looking TXT export keeps sender, date and content; JSON keeps binary bytes.
            with page.expect_download() as txt_download:
                page.click("#exportTxtButton")
            exported_txt=Path(txt_download.value.path()).read_text(encoding="utf-8-sig")
            assert "# user:" in exported_txt
            assert "登場人物" in exported_txt
            assert "[写真]" in exported_txt and "data:image" not in exported_txt
            parsed_again=page.evaluate("""text=>{
                const decoded=parseText(parseMultiline(text));
                return {self:decoded.meta.user,title:decoded.meta.title,rows:decoded.items.length};
            }""",exported_txt)
            assert parsed_again["self"]==project(page)["self"]
            assert parsed_again["title"]=="制作中のトーク"
            assert parsed_again["rows"]>=3
            page.click("#settingsClose")
            # Pointer drag directly on the bubble converts peer into system.
            peerId=project(page)["items"][1]["id"]
            grip=page.locator('[data-entry-id="'+peerId+'"] .balloon')
            box=grip.bounding_box()
            chat=page.locator("#chatContainer").bounding_box()
            x=box["x"]+box["width"]/2;y=box["y"]+box["height"]/2
            page.mouse.move(x,y);page.mouse.down()
            page.mouse.move(chat["x"]+chat["width"]/2,y+35,steps=8);page.mouse.up()
            changed=next(i for i in project(page)["items"] if i["id"]==peerId)
            assert changed["side"]=="system" and changed["type"]=="system",changed
            page.click("#undoButton")
            undone=next(i for i in project(page)["items"] if i["id"]==peerId)
            assert undone["side"]=="you"
            page.click("#redoButton")
            assert next(i for i in project(page)["items"] if i["id"]==peerId)["side"]=="system"
            # Touch-flavoured PointerEvents exercise left/right drop handling.
            # The iPhone-specific physical event/OS rendering remains a
            # separate true WebKit/Safari delivery check.
            def touch_move(side):
                page.evaluate("""({id, side}) => {
                    const row=[...document.querySelectorAll('[data-entry-id]')].find(el=>el.dataset.entryId===id);
                    const grip=row.querySelector('.balloon, .edit-system'),r=grip.getBoundingClientRect();
                    const container=document.getElementById('chatContainer').getBoundingClientRect();
                    const x=r.x+r.width/2,y=r.y+r.height/2;
                    const target=side==='you'?container.left+container.width*.10:
                                 container.left+container.width*.90;
                    const dispatch=(type,px,py)=>grip.dispatchEvent(new PointerEvent(type,{
                        bubbles:true,button:0,buttons:type==='pointerup'?0:1,
                        pointerId:55,pointerType:'touch',clientX:px,clientY:py
                    }));
                    return new Promise(resolve=>{
                        dispatch('pointerdown',x,y);
                        setTimeout(()=>{
                            dispatch('pointermove',target,y+30);
                            dispatch('pointerup',target,y+30);
                            resolve();
                        },400);
                    });
                }""",{"id":peerId,"side":side})
            touch_move("you")
            assert next(i for i in project(page)["items"] if i["id"]==peerId)["side"]=="you"
            touch_move("me")
            assert next(i for i in project(page)["items"] if i["id"]==peerId)["side"]=="me",{
                "after_second_touch":next(i for i in project(page)["items"] if i["id"]==peerId),
                "entry_markup":page.locator('[data-entry-id="'+peerId+'"]').get_attribute("class")
            }
            assert next(i for i in project(page)["items"] if i["id"]==peerId)["speaker"]=="制作主"
            touch_move("you")
            returned=next(i for i in project(page)["items"] if i["id"]==peerId)
            assert returned["side"]=="you" and returned["speaker"]=="登場人物",returned
            touch_move("me")
            final_touch=next(i for i in project(page)["items"] if i["id"]==peerId)
            assert final_touch["side"]=="me" and final_touch["speaker"]=="制作主",final_touch
            # A status string can describe an older save. Wait for the actual
            # latest peer side in IndexedDB before reloading the tab.
            def exact_save_ready():
                return page.evaluate("""async id => {
              const db=await new Promise((ok,fail)=>{
                const q=indexedDB.open('line-style-editor-cache',1);
                q.onsuccess=()=>ok(q.result);q.onerror=()=>fail(q.error);
              });
              try{
                const copies=await new Promise((ok,fail)=>{
                  const tx=db.transaction('document','readonly'),store=tx.objectStore('document');
                  const active=store.get('active'),protectedCopy=store.get('active-protected');
                  tx.oncomplete=()=>ok([active.result,protectedCopy.result]);
                  tx.onabort=()=>fail(tx.error);
                });
                // A previous intermediate drag also had side=me; observing
                // that older persisted state is NOT proof the latest edit saved.
                // The byte-for-byte current project must reach both CAS copies.
                const expected=JSON.stringify(window.talkEditor.getProject());
                return copies.every(raw=>raw===expected &&
                  JSON.parse(raw??'{}').items?.find(i=>i.id===id)?.side==='me');
              }finally{db.close();}
            }""",peerId)
            deadline=time.monotonic()+20.0
            while not exact_save_ready():
                if time.monotonic()>=deadline:
                    raise AssertionError("Latest editor document did not reach both IndexedDB copies before reload")
                page.wait_for_timeout(125)
            print("LINE_EXACT_SAVE_GATE_AWAITED_PASS",flush=True)
            count=len(project(page)["items"])
            # An independent test-owned marker identifies whole-origin storage
            # loss separately from the application's document-store behavior.
            page.evaluate("""async () => {
              localStorage.setItem('__line_ci_reload_marker','kept');
              const db=await new Promise((ok,fail)=>{
                const req=indexedDB.open('__line_ci_reload_marker',1);
                req.onupgradeneeded=()=>req.result.createObjectStore('marker');
                req.onsuccess=()=>ok(req.result);req.onerror=()=>fail(req.error);
              });
              try {
                await new Promise((ok,fail)=>{
                  const tx=db.transaction('marker','readwrite');
                  tx.objectStore('marker').put('kept','value');
                  tx.oncomplete=()=>ok();tx.onabort=()=>fail(tx.error);
                });
              }finally{db.close();}
            }""")
            print("LINE_PRE_RELOAD_ORIGIN "+json.dumps(page.evaluate("""async () => ({
              href:location.href,origin:location.origin,
              databaseNames:(await indexedDB.databases()).map(d=>d.name),
              hasLocalBackup:!!localStorage.getItem('line-style-editor-cache-backup')
            })"""),ensure_ascii=False),flush=True)
            page.reload()
            # A matching title is not evidence that asynchronous IDB restore
            # completed; wait for the exact persisted row/side after reload.
            try:
                page.wait_for_function("""({id, title}) => {
                    const editor=window.talkEditor;
                    if(!editor)return false;
                    const doc=editor.getProject();
                    return doc.title===title && doc.items.some(i=>i.id===id && i.side==='me');
                }""",arg={"id":peerId,"title":"制作中のトーク"},timeout=20000)
            except Exception:
                # Diagnostics only, on synthetic CI fixtures, with no chat contents.
                # A timeout here is a genuine unresolved restore requirement.
                try:
                    diagnostics=page.evaluate("""async id => {
                        const doc=window.talkEditor?.getProject?.();
                        const side=obj=>obj?.items?.find(i=>i.id===id)?.side??null;
                        const db=await new Promise((ok,fail)=>{
                          const req=indexedDB.open('line-style-editor-cache',1);
                          req.onsuccess=()=>ok(req.result);req.onerror=()=>fail(req.error);
                        });
                        try{
                          const copies=await new Promise((ok,fail)=>{
                            const tx=db.transaction('document','readonly'),store=tx.objectStore('document');
                            const a=store.get('active'),p=store.get('active-protected'),r=store.get('active-revision');
                            tx.oncomplete=()=>ok([a.result,p.result,r.result]);
                            tx.onabort=()=>fail(tx.error);
                          });
                          const parsed=raw=>{try{return JSON.parse(raw??'{}')}catch{return null}};
                          const marker=await new Promise((ok,fail)=>{
                            const req=indexedDB.open('__line_ci_reload_marker',1);
                            req.onsuccess=()=>ok(req.result);req.onerror=()=>fail(req.error);
                          });
                          let markerValue=null;
                          try{
                            markerValue=await new Promise((ok,fail)=>{
                              const tx=marker.transaction('marker','readonly');
                              const req=tx.objectStore('marker').get('value');
                              req.onsuccess=()=>ok(req.result??null);req.onerror=()=>fail(req.error);
                            });
                          }finally{marker.close();}
                          return {href:location.href,origin:location.origin,
                            markerIDB:markerValue,markerLocal:localStorage.getItem('__line_ci_reload_marker'),
                            databases:(await indexedDB.databases()).map(d=>d.name),
                            title:doc?.title,liveSide:side(doc),activeSide:side(parsed(copies[0])),
                            protectedSide:side(parsed(copies[1])),hasRevision:!!copies[2],
                            hasLocalBackup:!!localStorage.getItem('line-style-editor-cache-backup'),
                            itemCount:doc?.items?.length,storageStatus:document.querySelector('#sourceStatus')?.textContent?.slice(0,150)};
                        }finally{db.close();}
                    }""",peerId)
                    print("LINE_RESTORE_DIAGNOSTIC "+json.dumps(diagnostics,ensure_ascii=False),flush=True)
                except Exception as diagnostic_error:
                    print("LINE_RESTORE_DIAGNOSTIC_UNAVAILABLE "+str(diagnostic_error),flush=True)
                raise
            assert len(project(page)["items"])==count
            assert next(i for i in project(page)["items"] if i["id"]==peerId)["side"]=="me"
            page.click("#menuToggle");page.click('[data-toggle-section="editorSettings"]')
            page.set_input_files("#projectFileInput",{"name":"reimport.json","mimeType":"application/json","buffer":json.dumps(exported,ensure_ascii=False).encode("utf-8")})
            page.wait_for_function("window.talkEditor.getProject().items.length>0")
            assert project(page)["title"]=="制作中のトーク"
            page.set_input_files("#projectFileInput",{"name":"bad.json","mimeType":"application/json","buffer":b"{not-json"})
            page.wait_for_function("document.querySelector('#sourceStatus').dataset.state==='error'")
            assert project(page)["title"]=="制作中のトーク"
            assert page.locator("#editorErrorToast").is_visible()
            # Oversized projects must be rejected BEFORE File.text is called,
            # to avoid an unnecessary 120MB+ allocation on mobile Safari.
            rejected=page.evaluate("""async () => {
                let read=false;
                const before=JSON.stringify(window.talkEditor.getProject());
                await window.talkEditor.importProject({
                    size:130*1024*1024, text:async()=>{read=true;return '{}';}
                });
                return {read,unchanged:before===JSON.stringify(window.talkEditor.getProject())};
            }""")
            assert not rejected["read"] and rejected["unchanged"],rejected
            assert page.locator("#editorErrorToast").is_visible()
            page.click("#settingsClose")
            # Audit: a date chip is visually shortened in the current year,
            # but opening and closing inline editing must NOT erase the year.
            original=project(page)
            canonical=page.evaluate("() => new Date().getFullYear()+'/10/13(火)'")
            auditDoc={**original,"items":[
                {"id":"same-date-id","type":"date","side":"system","speaker":"",
                 "content":canonical,"time":"","media":None,"previousType":"text","callKind":""}
            ]}
            page.evaluate("p=>window.talkEditor.replaceProject(p)",auditDoc)
            pill=page.locator(".centered-entry [data-edit-body]").first
            assert pill.inner_text()=="10/13(火)"
            pill.dblclick()
            assert pill.inner_text()==canonical
            pill.press("Tab")
            assert project(page)["items"][0]["content"]==canonical, "doubletap/blur erased date year"
            assert page.locator(".centered-entry [data-edit-body]").first.inner_text()=="10/13(火)"
            # A changed short date retains the original year in stored data.
            pill=page.locator(".centered-entry [data-edit-body]").first
            pill.dblclick();pill.fill("9/20(日)");pill.press("Tab")
            new_date=project(page)["items"][0]["content"]
            assert new_date.endswith("/09/20(日)") and new_date[:4]==canonical[:4],new_date
            # Center date dropped into own side becomes an ordinary text
            # message, not an invisible side update while still centered.
            page.evaluate("""() => {
                const row=document.querySelector('.centered-entry'),target=row.querySelector('.edit-system');
                const r=target.getBoundingClientRect(),c=document.querySelector('#chatContainer').getBoundingClientRect();
                const x=r.x+r.width/2,y=r.y+r.height/2,dest=c.right-c.width*.10;
                const fire=(type,px,py)=>target.dispatchEvent(new PointerEvent(type,{
                    bubbles:true,pointerType:'mouse',pointerId:480,button:0,
                    buttons:type==='pointerup'?0:1,clientX:px,clientY:py
                }));
                fire('pointerdown',x,y);fire('pointermove',dest,y+12);fire('pointerup',dest,y+12);
            }""")
            moved=project(page)["items"][0]
            assert moved["side"]=="me" and moved["type"]=="text",moved
            # Duplicate imported IDs must not make the second item edit/delete
            # target the first. A malformed null item must reject atomically.
            dupe={"version":1,"title":"重複ID検証","self":"自分","mode":"direct",
                "scale":120,"theme":"normal",
                "participants":[{"name":"自分","avatar":""},{"name":"相手","avatar":""}],
                "items":[
                    {"id":"dupe-id","type":"text","side":"me","speaker":"自分",
                     "content":"一行目","time":"10:01"},
                    {"id":"dupe-id","type":"text","side":"me","speaker":"自分",
                     "content":"二行目","time":"10:02"}
                ]}
            page.evaluate("p=>window.talkEditor.replaceProject(p)",dupe)
            rows=project(page)["items"]
            assert len(rows)==2 and rows[0]["id"]!=rows[1]["id"],rows
            second=page.locator('[data-edit-body]').nth(1)
            second.dblclick();second.fill("二行目だけ編集");second.press("Tab")
            assert [i["content"] for i in project(page)["items"]]==["一行目","二行目だけ編集"]
            assert page.evaluate("""() => {
                const before=JSON.stringify(window.talkEditor.getProject());
                try{
                    const p=window.talkEditor.getProject();p.items=[null];
                    window.talkEditor.replaceProject(p);
                    return false;
                }catch{return JSON.stringify(window.talkEditor.getProject())===before;}
            }""")
            # Legacy sample [stk_2345.svg] must be visually treated as a
            # sticker, not a photograph. A non-image file must be rejected.
            legacy={**original,"items":[
                {"id":"legacy-sticker-1","type":"attachment","side":"you",
                 "speaker":"相手","content":"[stk_2345.svg]",
                 "time":"22:36","media":None,"previousType":"text","callKind":""}
            ]}
            page.evaluate("p=>window.talkEditor.replaceProject(p)",legacy)
            mark=page.locator(".unassigned-stamp").first
            assert mark.count()==1
            assert mark.locator("img").get_attribute("src")=="./default/default-stamp.png"
            mark.click()
            page.set_input_files("#inlineMediaInput",{"name":"not-image.pdf",
                "mimeType":"application/pdf","buffer":b"not an image"})
            assert not project(page)["items"][0]["media"]
            assert page.locator("#editorErrorToast").is_visible()
            page.locator(".unassigned-stamp").first.click()
            page.set_input_files("#inlineMediaInput",{"name":"valid.png",
                "mimeType":"image/png","buffer":PNG})
            page.wait_for_function("""() => !!window.talkEditor.getProject().items[0].media""")
            assert project(page)["items"][0]["content"]=="[stk_2345.svg]"
            assert page.locator(".bound-stamp img").count()==1
            page.evaluate("p=>window.talkEditor.replaceProject(p)",original)
            assert not errors,errors
            assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
            if width==390:page.screenshot(path=str(OUT/"editor_390.png"))
            print("EDITOR_OK",json.dumps({"width":width,"rows":count,"savedAfterReload":True,
                   "media":True,"dragUndoRedo":True,"title":project(page)["title"]},ensure_ascii=False),flush=True)
            context.close()
        browser.close()
if __name__=="__main__":main()
