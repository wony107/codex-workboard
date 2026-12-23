'use strict'
function when(value){
 return new Date(value).toLocaleString('ko-KR',{dateStyle:'medium',timeStyle:'medium',hour12:false,timeZone:'Asia/Seoul'})+' (한국 시간)'
}
$('config').onclick=async()=>{
 try{
  config=await api('config')
  show(`<h2>AI 설정</h2><p>채팅 분석과 마크다운 다듬기에만 사용합니다.</p>
  <label>모델<select id="model">${Object.keys(config.models).map(m=>`<option>${esc(m)}</option>`).join('')}</select></label>
  <label>추론 수준<select id="effort"></select></label>
  <p class="muted">이 PC의 Codex 로그인과 사용량을 이용합니다. API 키는 저장하지 않습니다.</p>
  <details><summary>최근 동기화 기록</summary>${config.events.map(e=>`<p class="muted">${when(e.time)} · ${e.reviewed}건 검토 · ${e.applied}건 반영</p>`).join('')||'기록 없음'}</details>
  <div class="actions"><button class="mini" id="stop">서버 종료</button><span class="spacer"></span>${cancel}<button class="primary" id="storeCfg">저장</button></div>`)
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
