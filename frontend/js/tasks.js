'use strict'
const states=['진행 중','예정','대기','선택','완료']
function task(title,project,state,info,notes,next,links,date=''){
 return {title,project,state,info,notes,next,links:links,date,done:state===4}
}
const $=id=>document.getElementById(id), modal=$('modal')
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const uuid=/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i
const url=id=>'vscode://openai.chatgpt/local/'+id
const arrow='<svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M3 13 13 3M4 3h9v9"/></svg>'
function valid(a){
 return Array.isArray(a)&&a.every(t=>t&&['title','project','date','next','info'].every(k=>typeof t[k]==='string')&&typeof t.done==='boolean'&&Number.isInteger(t.state)&&states[t.state]&&Array.isArray(t.notes)&&t.notes.every(x=>typeof x==='string')&&Array.isArray(t.links)&&t.links.every(x=>Array.isArray(x)&&uuid.test(x[0])&&typeof x[1]==='string'))
}
let tasks=[], filter=-1, timer
const expanded=new Set()
function notice(msg){
 const box=$('notice')
 box.textContent=msg
 if(box.showPopover)box.showPopover()
 clearTimeout(timer)
 timer=setTimeout(()=>box.hidePopover?.(),3000)
}
const iso=()=>new Date().toLocaleDateString('sv-SE')
const day=d=>new Date(d+'T12:00:00').toLocaleDateString('ko-KR',{month:'long',day:'numeric',weekday:'short'})
const state=t=>t.done?4:t.state===4?0:t.state
function priority(t){
 if(t.done)return 5
 if(t.date&&t.date<=iso())return -1
 return [0,2,1,3][state(t)]
}
function render(){
 $('today').textContent=new Date().toLocaleDateString('ko-KR',{year:'numeric',month:'long',day:'numeric',weekday:'long'})
 const order=tasks.map((_,i)=>i).sort((a,b)=>priority(tasks[a])-priority(tasks[b]))
 const first=order.find(i=>!tasks[i].done), focus=tasks[first]
 $('focus').innerHTML=focus?`<span class="eyebrow">${['지금 할 일','예정된 일','확인 대기','선택 과제'][state(focus)]}　/　${esc(focus.project)}</span>
 <h2>${esc(focus.title)}</h2><p>${esc(focus.next||focus.notes[0]||focus.info)}</p>
 <button data-focus="${first}">진행 상황 보기　→</button>`:'<h2>모든 업무를 마쳤어요.</h2><p>완료한 업무에서 언제든 마크다운을 만들 수 있어요.</p>'
 const done=tasks.filter(t=>t.done).length
 $('filters').innerHTML=['전체',...states].map((s,j)=>`<button data-state="${j-1}" class="${filter===j-1?'active':''}" aria-pressed="${filter===j-1}">${s}<b>${tasks.filter(t=>!j||state(t)===j-1).length}</b></button>`).join('')+`<span class="spacer"></span><div class="flex muted"><progress value="${done}" max="${tasks.length||1}" aria-label="완료 건수"></progress>${done} / ${tasks.length} 완료</div>`
 $('list').innerHTML=order.filter(i=>filter===-1||state(tasks[i])===filter).map(i=>{
  const t=tasks[i],s=state(t),open=expanded.has(i)
  const title=t.links.length?`<a href="${url(t.links[0][0])}" title="대화 열기 · ${esc(t.links[0][1])}">${esc(t.title)}${arrow}</a>`:`<strong>${esc(t.title)}</strong>`
  const meta=[t.project,t.date&&day(t.date),t.done&&t.state!==4?'완료 처리됨':t.info].filter(Boolean)
  return `<article id="row${i}" class="${t.done?'done':''}"><div class="line">
  <input type="checkbox" aria-label="${esc(t.title)} 완료" ${t.done?'checked':''} data-check="${i}">
  <div class="name">${title}<div class="meta">${meta.map(m=>'<span>'+esc(m)+'</span>').join('')}</div></div>
  <span class="tag s${s}">${states[s]}</span>
  <button class="mini" data-act="toggle" aria-expanded="${open}">요약 <svg width="13" height="13" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" style="transform:rotate(${open?180:0}deg)"><path d="m3 6 5 5 5-5"/></svg></button></div>
  ${open?`<div class="detail"><b>진행 상황</b>
  <ul>${t.notes.map(n=>'<li>'+esc(n)+'</li>').join('')||'<li>수정에서 진행 상황을 입력하세요.</li>'}</ul>
  ${t.done&&t.result?'<p class="next"><b>완료 결과　</b>'+esc(t.result)+'</p>':''}
  ${t.next&&!t.done?`<div class="next"><b>다음 할 일　</b>${esc(t.next)}</div>`:''}
  ${t.links.map(([id,name],j)=>`<div class="tools"><a href="${url(id)}">${esc(name)} ${arrow}</a><button class="mini" data-act="copy" data-j="${j}">표시 이름 복사</button><button class="mini" data-act="cmd" data-j="${j}" title="VS Code 연결이 안 되면 PowerShell에 붙여넣으세요">열기 명령 복사</button></div>`).join('')}
  <div class="actions"><button class="mini" data-act="edit">수정</button><button class="mini" data-act="md">Notion 마크다운</button><button class="danger" data-act="delete">삭제</button></div></div>`:''}</article>`
 }).join('')||'<div class="empty muted">이 상태의 업무가 없어요.</div>'
}
function show(html){
 modal.innerHTML=html
 if(!modal.open)modal.showModal()
 modal.scrollTop=0
}
const cancel='<button type="button" class="btn" data-close>취소</button>'
modal.addEventListener('click',e=>{if(e.target.hasAttribute('data-close'))modal.close()})
function ask(title,msg,yes,cb,no='취소'){
 show(`<h2>${esc(title)}</h2><p>${esc(msg)}</p><div class="actions end"><button class="btn" data-close>${no}</button><button class="primary" id="ok">${yes}</button></div>`)
 $('ok').onclick=()=>{modal.close();cb()}
}
function download(name,data){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([data],{type:'text/plain;charset=utf-8'}))
 a.download=name
 a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
async function copy(text){
 try{await navigator.clipboard.writeText(text);notice('복사했어요.')}
 catch{
  show('<h2>직접 복사</h2><p>선택된 내용을 Ctrl+C로 복사하세요.</p><textarea id="manual" rows="9" readonly></textarea><button class="btn" data-close>닫기</button>')
  $('manual').value=text;$('manual').select()
 }
}
function formatMarkdown(t){
 const sections=['## '+t.title,'- 프로젝트 · '+t.project+'\n- 상태 · '+states[state(t)]]
 const notes=[...t.notes]
 if(notes.length)sections.push('### 진행 내용\n'+notes.map(n=>'- '+n).join('\n'))
 if(t.done&&t.result)sections.push('### 완료 결과\n- '+t.result)
 if(!t.done&&t.next)sections.push('### 다음 할 일\n- [ ] '+t.next)
 return sections.join("\n\n")
}
function markdown(t){
 show(`<h2>Notion용 마크다운</h2><p class="muted">필요한 내용을 다듬고 복사하거나 .md로 저장하세요. 여기서의 수정은 업무 요약에 반영되지 않아요.</p>
 <textarea rows="13" id="md" aria-label="마크다운 초안"></textarea>
 <label id="draftRange">AI로 다듬기 · 연결된 대화 조회 범위
  <select id="draftDays">
   <option value="-1">업무 기록만</option>
   <option value="1">최근 하루</option><option value="7" selected>최근 7일</option>
   <option value="30">최근 30일</option><option value="0">전체 기간</option>
  </select>
 </label>
 <section id="draftPreview" hidden></section>
 <div class="actions end"><button class="btn" data-close>닫기</button><button class="btn" id="aidraft">AI로 다듬기</button><button class="btn" id="mdfile">.md 저장</button><button class="primary" id="mdcopy">복사</button></div>`)
 $('md').value=formatMarkdown(t)
 const range=$('draftDays')
 if(!t.links.length){range.value='-1';range.disabled=true}
 $('aidraft').onclick=async e=>{
  const b=e.target,box=$('md')
   const panel=$('draftPreview'),days=Number(range.value)
   range.disabled=true
   b.disabled=true;b.textContent='연결된 대화 확인 중…'
   try{
    const {payload:p,fingerprint}=await api('markdown/preview',{...t,days})
    if(!b.isConnected||!modal.open)return
    panel.hidden=false
    panel.innerHTML=`<h3>Codex 전송 전 확인</h3>
     <p>${days===-1?'대화를 읽지 않고 업무 기록만 사용합니다.':p.messages.length?'연결된 대화 '+p.threads.length+'개 · 메시지 '+p.messages.length+'개':'조회 범위에 메시지가 없어 업무 기록만 사용합니다.'}</p>
     ${p.missing_count||p.omitted||p.clipped?`<p>찾지 못한 대화 ${p.missing_count}개 · 제외한 메시지 ${p.omitted}개 · 일부 생략한 메시지 ${p.clipped}개</p>`:''}
     <p class="muted">민감한 정보가 남아 있으면 취소하세요. 작성 시 Codex 사용량이 발생하며 현재 초안이 교체됩니다.</p>
     <details><summary>실제 전송할 데이터 보기</summary><blockquote>${esc(JSON.stringify(p,null,2))}</blockquote></details>
     <div class="actions end"><button class="btn" id="draftCancel">취소</button><button class="primary" id="draftSend">Codex로 작성</button></div>`
    b.hidden=true
    const reset=()=>{panel.hidden=true;panel.replaceChildren();b.hidden=false;box.readOnly=false;range.disabled=!t.links.length}
    $('draftCancel').onclick=reset
    $('draftSend').onclick=async()=>{
     box.readOnly=true
     panel.textContent='이슈 배경부터 후속 작업까지 정리하고 있어요…'
     try{box.value=(await api('markdown',{task:t,fingerprint,days})).markdown;box.scrollTop=0}
     catch(err){notice(err.message)}
     finally{reset()}
    }
   }
  catch(err){notice(err.message)}
  finally{b.disabled=false;b.textContent='AI로 다듬기';if(panel.hidden)range.disabled=!t.links.length}
 }
 $('mdcopy').onclick=()=>copy($('md').value)
 $('mdfile').onclick=()=>download(t.title.replace(/[\\/:*?"<>|]/g,'_')+'.md',$('md').value)
}
function edit(i){
 const old=tasks[i],t=old||task('','',0,'',[],'',[])
 show(`<form id="editor"><h2>업무 ${old?'수정':'추가'}</h2>
 <label>업무명<input required id="title" value="${esc(t.title)}"></label>
 <div class="flex"><label>프로젝트<input id="project" value="${esc(t.project)}"></label><label>상태<select id="state">${states.map((s,j)=>`<option value="${j}" ${state(t)===j?'selected':''}>${s}</option>`).join('')}</select></label></div>
 <div class="flex"><label>일정<input type="date" id="date" value="${esc(t.date)}"></label><label>짧은 메모<input id="info" value="${esc(t.info)}"></label></div>
 <label>진행 상황 · 한 줄에 한 항목<textarea rows="4" id="notes">${esc(t.notes.join('\n'))}</textarea></label>
 <label>다음 할 일<input id="next" value="${esc(t.next)}"></label>
 <label>완료 결과 · 선택<input id="result" value="${esc(t.result||'')}"></label>
 <label>Codex 대화 · 한 줄에 ID 또는 링크와 대화 제목 입력<textarea rows="2" placeholder="대화 ID 또는 vscode://openai.chatgpt/local/… 대화 제목" id="links">${esc(t.links.map(x=>x.join(' ')).join('\n'))}</textarea></label>
 <small>첫 번째 대화를 업무 제목에 연결합니다. 비워 둬도 됩니다.</small>
 <div class="actions end">${cancel}<button class="primary">저장</button></div></form>`)
 $('editor').onsubmit=e=>{
  e.preventDefault()
  const v=k=>$(k).value.trim(), lines=k=>v(k).split('\n').map(x=>x.trim()).filter(Boolean)
  if(!v('title'))return $('title').focus()
  const links=lines('links').map(x=>{
   const [src,...name]=x.split(/\s+/)
   return [src.replace(/^vscode:\/\/openai\.chatgpt\/local\//i,''),name.join(' ')||v('title')]
  })
  if(links.some(x=>!uuid.test(x[0])))return notice('Codex 대화 ID를 확인하세요.')
  const s=Number(v('state')),done=s===4
  const updated={title:v('title'),project:v('project'),state:done?(old?.state??4):s,date:v('date'),info:v('info'),notes:lines('notes'),next:v('next'),links,done,result:done?v('result'):''}
  if(old)tasks[i]=updated
  else tasks.push(updated)
  modal.close();filter=-1;save()
  if(done&&!old?.done)offer(updated)
 }
}
function offer(t){
 show(`<h2>Notion용 마크다운으로 정리할까요?</h2>
 <p>${esc(t.title)} 업무를 완료했어요.</p>
 <label>완료 결과 · 선택<input id="outcome" value="${esc(t.result||t.next)}"></label>
 <small>결과를 수정하면 업무 요약에도 저장돼요.</small>
 <div class="actions end"><button class="btn" id="later">나중에</button><button class="primary" id="ok">정리하기</button></div>`)
 const finish=write=>{
  t.result=$('outcome').value.trim()
  modal.close();save()
  if(write)markdown(t)
 }
 $('later').onclick=()=>finish(false)
 $('ok').onclick=()=>finish(true)
}
$('add').onclick=()=>edit(-1)
$('filters').onclick=e=>{
 const b=e.target.closest('[data-state]')
 if(b){filter=Number(b.dataset.state);render()}
}
$('focus').onclick=e=>{
 const b=e.target.closest('[data-focus]')
 if(b){
  const i=Number(b.dataset.focus)
  filter=-1;expanded.add(i);render()
  $('row'+i).scrollIntoView({behavior:'smooth',block:'center'})
 }
}
$('list').onchange=e=>{
 if(!e.target.matches('[data-check]'))return
 const t=tasks[Number(e.target.dataset.check)]
 t.done=e.target.checked
 if(!t.done&&t.state===4){t.state=0;t.info='다시 진행 중'}
 save()
 if(t.done)offer(t)
}
$('list').onclick=e=>{
 const b=e.target.closest('button')
 if(!b)return
 const i=Number(b.closest('article').id.slice(3)),t=tasks[i],link=t.links[Number(b.dataset.j)]
 switch(b.dataset.act){
 case 'toggle':expanded.has(i)?expanded.delete(i):expanded.add(i);render();$('row'+i).querySelector('button').focus({preventScroll:true});break
 case 'copy':copy(link[1]);break
 case 'cmd':copy(`& "$env:LOCALAPPDATA\\Programs\\Microsoft VS Code\\Code.exe" --open-url "${url(link[0])}"`);break
 case 'edit':edit(i);break
 case 'md':markdown(t);break
 case 'delete':ask('업무를 삭제할까요?',t.title+' 항목만 삭제합니다. 원본 대화는 유지돼요.','삭제',()=>{tasks.splice(i,1);expanded.clear();save()});break
 }
}
$('backup').onclick=()=>download('업무-체크리스트-'+iso()+'.json',JSON.stringify(tasks,null,2))
$('restore').onclick=()=>$('file').click()
$('file').onchange=async e=>{
 const file=e.target.files[0];e.target.value=''
 if(!file)return
 try{
  const data=JSON.parse(await file.text())
  if(!valid(data))throw Error()
  ask('백업을 불러올까요?','현재 목록을 백업에 있는 업무 '+data.length+'개로 교체합니다.','불러오기',()=>{tasks=data;expanded.clear();filter=-1;save()})
 }catch{notice('올바른 업무 백업 파일을 선택하세요.')}
}
