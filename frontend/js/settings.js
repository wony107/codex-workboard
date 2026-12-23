'use strict'
function when(value){
 return new Date(value).toLocaleString('ko-KR',{dateStyle:'medium',timeStyle:'medium',hour12:false,timeZone:'Asia/Seoul'})+' (한국 시간)'
}
function usageReport({totals,calls}){
 const labels={sync:'채팅 동기화',markdown:'Notion 문서'}
 const num=n=>n==null?'미확인':n.toLocaleString('ko-KR')
 if(!calls.length)return '<p>아직 AI 호출 기록이 없어요.</p>'
 const sums=Object.entries(totals).map(([op,t])=>
  `<p><b>${labels[op]} · ${num(t.total)} 토큰</b> · 측정 ${t.measured}회 · 미확인 ${t.unknown}회</p>`).join('')
 return sums+`<p class="muted">누적 입력과 출력의 합계입니다. 캐시와 추론은 각각 입력과 출력에 포함됩니다. 미확인 건은 합계에서 제외합니다.</p>
 <div class="usage-list">${calls.map(c=>{
  const t=c.tokens
  return `<article><b>${labels[c.operation]}${c.title?' · '+esc(c.title):''}</b> ${c.success?'':'(실패)'}
   <p>${t?num(t.input_tokens+t.output_tokens)+' 토큰 · 입력 '+num(t.input_tokens)+' / 출력 '+num(t.output_tokens):'토큰 미확인'}</p>
   ${t?`<small>캐시 입력 ${num(t.cached_input_tokens)} · 추론 출력 ${num(t.reasoning_output_tokens)}</small><br>`:''}
   <small>${when(c.time)} · ${esc(c.model)} / ${esc(c.effort)} · 대화 ${c.threads}개 · 메시지 ${c.messages}개</small></article>`
 }).join('')}</div>`
}
$('config').onclick=async()=>{
 try{
  config=await api('config')
  show(`<h2>AI 설정</h2><p>채팅 분석과 마크다운 다듬기에만 사용합니다.</p>
  <label>모델<select id="model">${Object.keys(config.models).map(m=>`<option>${esc(m)}</option>`).join('')}</select></label>
  <label>추론 수준<select id="effort"></select></label>
  <p class="muted">이 PC의 Codex 로그인과 사용량을 이용합니다. API 키는 저장하지 않습니다.</p>
  <details id="usage"><summary>작업별 토큰 사용량</summary><div id="usageBody"></div></details>
  <details><summary>최근 동기화 기록</summary>${config.events.map(e=>`<p class="muted">${when(e.time)} · ${e.reviewed}건 검토 · ${e.applied}건 반영</p>`).join('')||'기록 없음'}</details>
  <div class="actions"><button class="mini" id="stop">서버 종료</button><span class="spacer"></span>${cancel}<button class="primary" id="storeCfg">저장</button></div>`)
  $('usage').ontoggle=async e=>{
   if(!e.target.open)return
   const body=$('usageBody')
   body.textContent='불러오는 중…'
   try{body.innerHTML=usageReport(await api('usage'))}
   catch(err){body.textContent=err.message}
  }
  $('stop').onclick=async()=>{
   if(!confirm('열려 있는 모든 업무 보드의 서버를 종료할까요?'))return
   await queue
   try{await api('shutdown',{});document.body.textContent='서버가 종료됐습니다. 이 창을 닫고 바로가기로 다시 열 수 있어요.'}
   catch(err){notice(err.message)}
  }
  $('model').value=config.settings.model
  $('model').onchange=()=>{
   const levels=config.models[$('model').value]
   $('effort').innerHTML=levels.map(x=>`<option>${esc(x)}</option>`).join('')
   if(levels.includes(config.settings.effort))$('effort').value=config.settings.effort
  }
  $('model').onchange()
  $('storeCfg').onclick=async()=>{
   try{
    config=await api('config',{model:$('model').value,effort:$('effort').value},'PUT')
    modal.close();notice('설정을 저장했어요.')
   }catch(err){notice(err.message)}
  }
 }catch(err){notice(err.message)}
}
