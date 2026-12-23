'use strict'
function busy(msg){
 show(`<h2>${msg}</h2><p>완료될 때까지 이 창을 열어 두세요.</p><progress></progress>`)
}
function fail(err){
 show(`<h2>동기화를 완료하지 못했어요</h2><p>${esc(err.message)}</p><button class="btn" data-close>닫기</button>`)
}
$('sync').onclick=()=>pickThreads(false)
async function pickThreads(resume){
 await queue
 if(writeError)return notice('목록 저장 오류를 먼저 확인하세요.')
 try{
  const {titles,remaining}=await api('threads?picker=true&resume='+resume)
  const linked=new Map(tasks.filter(t=>!t.done&&t.state<3).flatMap(t=>t.links))
  const all=Object.entries(titles).reverse().sort(([a],[b])=>Number(linked.has(b))-Number(linked.has(a)))
  const more=remaining&&!resume?`<button class="btn" id="resume">남은 검토 이어가기 · 대화 ${remaining}개</button>`:''
  if(!all.length){
   show(`<h2>동기화할 대화가 없어요</h2><p>조회할 메시지가 있는 대화를 찾지 못했어요. Codex를 호출하지 않았습니다.</p>${more} <button class="btn" data-close>닫기</button>`)
   if(more)$('resume').onclick=()=>pickThreads(true)
   return
  }
  show(`<h2>${resume?'남은 검토 이어가기':'채팅 동기화'}</h2>${more}
   <p class="muted">${resume?'이전 전송 한도를 넘긴 메시지만 조회합니다.':'첫 동기화 이후에는 마지막 동기화 때부터 새 메시지가 있는 대화만 표시합니다. 진행 중·예정·대기 업무에 연결된 대화를 미리 선택했어요.'} 최대 50개까지 선택하세요.</p>
   <label ${resume?'hidden':''}>조회 기간<select id="days"><option value="0">대화별 마지막 검토 이후 (처음이면 최근 7일)</option><option value="1">최근 하루</option><option value="7">최근 7일</option><option value="30">최근 30일</option></select></label>
   <label>대화 찾기<input type="search" id="search" placeholder="제목으로 검색"></label>
   <div class="thread-box">${all.map(([id,name])=>`<label><input type="checkbox" value="${esc(id)}" ${resume||linked.has(id)?'checked':''}>${esc(name)}</label>`).join('')}</div>
   <div class="actions"><button class="mini" id="none">전체 해제</button><span class="muted" id="total"></span></div>
   <div class="actions end">${cancel}<button class="primary" id="scan">전송 내용 확인</button></div>`)
  const checks=[...modal.querySelectorAll('input[type=checkbox]')]
  const selected=()=>checks.filter(b=>b.checked).map(b=>b.value)
  const count=()=>$('total').textContent=selected().length+'개 선택'
  for(const b of checks)b.onchange=count
  count()
  $('none').onclick=()=>{checks.forEach(b=>b.checked=false);count()}
  $('search').oninput=e=>checks.forEach(b=>b.parentNode.hidden=!b.parentNode.textContent.toLowerCase().includes(e.target.value.toLowerCase()))
  if(more)$('resume').onclick=()=>pickThreads(true)
  $('scan').onclick=()=>preview({threads:selected(),days:Number($('days').value),resume})
 }catch(err){fail(err)}
}
async function preview(q){
 if(q.threads.length>50)return notice('대화를 50개 이하로 선택하세요.')
 if(!q.threads.length)return notice('대화를 선택하세요.')
 try{
  busy('로컬 대화 확인 중')
  const b=await api('scan',q)
  if(!modal.open)return
  q.fingerprint=b.fingerprint
  const n=b.messages.length
  show(`<h2>${n?'Codex 전송 전 확인':'새 메시지가 없어요'}</h2>
   <p>${n}개 메시지 · ${esc(config.settings.model)} / ${esc(config.settings.effort)}</p>
   ${b.excluded?`<p>조회 대상에서 벗어난 대화 ${b.excluded}개를 제외했습니다.</p>`:''}
   ${b.missing.length?'<p>찾을 수 없는 대화 · '+esc(b.missing.join(', '))+'</p>':''}
   ${b.remaining?`<p>검토 후 ‘남은 검토 이어가기’에서 메시지 ${b.remaining}개를 확인하세요.</p>`:''}
   ${n?`<p class="muted">대화 제목, 업무 연결 정보, 진행 중·예정·대기 업무 전체와 메시지가 Codex에 전달되고 사용량이 발생합니다. 민감한 정보가 있으면 취소하세요. 메시지당 최대 2,500자를 사용합니다.</p>
    <details><summary>실제 전송할 데이터 보기</summary><div id="raw"><blockquote>${esc(JSON.stringify(b.payload,null,2))}</blockquote></div></details>`:''}
   <div class="actions end">${cancel}${n?'<button class="primary" id="analyze">Codex로 분석</button>':''}</div>`)
  if(n)$('analyze').onclick=async()=>{
   try{
    busy('변경 사항 분석 중')
    const result=await api('analyze',q)
    if(modal.open)review(result)
   }catch(err){fail(err)}
  }
 }catch(err){fail(err)}
}
function review(r){
 show(`<h2>${r.changes.length?'변경 제안 '+r.changes.length+'건':'확인된 변경이 없어요'}</h2>
 <p class="muted">선택한 항목만 반영합니다. 검토를 마치면 선택하지 않은 제안은 건너뛰고 동기화 시각을 기록합니다.</p>
 <div class="review">${r.changes.map((c,i)=>{
 const old=tasks[c.task],t=c.after
 return `<article><label class="decision"><input type="checkbox" value="${i}"><strong>${old?'반영':'신규 추가'}　${esc(t.title)}</strong></label>
 ${old?`<p class="muted">기존　${states[state(old)]} · ${esc(old.info||old.next)}</p>`:''}
 <p>변경　<b>${states[state(t)]}</b> · ${esc(t.notes.at(-1))}</p>
 ${t.next?'<p>다음　'+esc(t.next)+'</p>':''}
 <blockquote>${esc(c.quote)}</blockquote><small>${when(c.time)} · ${c.role==='user'?'사용자':'Codex'}</small>
 <p><a href="${url(c.uid)}">${esc(c.chat)} ↗</a></p></article>`
 }).join('')}</div>
 <div class="actions sticky end">${cancel}<button class="primary" id="apply">검토 완료</button></div>`)
 const selected=()=>[...modal.querySelectorAll(':checked')].map(b=>Number(b.value))
 modal.querySelectorAll('input').forEach(b=>b.onchange=()=>$('apply').textContent=selected().length?'선택 '+selected().length+'건 반영':'검토 완료')
 $('apply').onclick=async()=>{
  const picks=selected()
  const finished=picks.map(i=>r.changes[i]).filter(c=>c.after.done)
  $('apply').disabled=true
  try{
   const b=await api('commit',{token:r.token,selected:picks})
   tasks=b.tasks;version=b.version;filter=-1;expanded.clear()
   modal.close();render()
   config=await api('config');updateLast()
   notice(picks.length+'건 반영 완료'+(r.remaining?' · 남은 메시지 '+r.remaining+'개':''))
   if(finished.length)ask('완료한 업무를 정리할까요?',finished.map(c=>c.after.title).join(', '),'마크다운 만들기',()=>{
    const docs=finished.map(c=>formatMarkdown(c.after))
    markdown(finished[0].after)
    $('md').value=docs.join('\n\n')
    if(docs.length>1)$('aidraft').hidden=$('draftRange').hidden=true
   },'나중에')
  }catch(err){fail(err)}
 }
}
