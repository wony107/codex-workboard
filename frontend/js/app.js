'use strict'
let version, queue=Promise.resolve(), writeError=false, config
async function api(path,body,method=body?'POST':'GET'){
 const res=await fetch('/api/'+path,{method,headers:{'X-Workboard':'1','Content-Type':'application/json'},body:JSON.stringify(body)})
 const data=await res.json().catch(()=>null)
 if(!res.ok)throw Error(typeof data?.detail==='string'?data.detail:'요청을 처리하지 못했어요. 입력값과 서버 상태를 확인하세요.')
 return data
}
function save(){
 render()
 const snapshot=structuredClone(tasks)
 $('storage').textContent='저장 중…'
 queue=queue.then(async()=>{
  if(writeError)return
  const result=await api('board',{version,tasks:snapshot},'PUT')
  version=result.version
  $('storage').textContent='이 PC에 저장됨 · 최근 50개 변경 자동 백업'
 }).catch(err=>{
  writeError=true
  $('storage').textContent=err.message+' 저장하지 못했어요. 백업 저장 후 새로고침하세요.'
  notice($('storage').textContent)
 })
}
function updateLast(){
 const e=config.last[0]
 $('last').textContent=e?'마지막 동기화　'+when(e.time)+'　·　검토 '+e.reviewed+'건　·　반영 '+e.applied+'건':'마지막 동기화　아직 동기화한 기록이 없어요.'
 $('last').style.marginTop='16px'
}
async function start(){
 const b=await api('board')
 tasks=b.tasks;version=b.version
 config=await api('config')
 updateLast()
 $('storage').textContent='이 PC에 자동 저장 · 최근 50개 변경 자동 백업'
 render()
 if(location.hash==='#migrated'){
  history.replaceState(null,'','/')
  await api('finish-import',{})
 }
 if(location.hash.startsWith('#import=')){
  const data=location.hash.slice(8)
  history.replaceState(null,'','/')
  const changes=JSON.parse(decodeURIComponent(data))
  const old=changes.map(({index,fields})=>({...tasks[index],...fields}))
  if(valid(old)){
   show('<h2>이전 목록을 가져올까요?</h2><p>브라우저에 저장한 업무 '+old.length+'개가 있어요. 변경한 내용을 포함합니다.</p><div class="actions end"><button class="btn" id="skip">현재 목록 유지</button><button class="primary" id="import">가져오기</button></div>')
   $('skip').onclick=async()=>{await api('finish-import',{});modal.close()}
   $('import').onclick=async()=>{tasks=old;save();await queue;if(!writeError)await api('finish-import',{});modal.close()}
  }
 }
}
start().catch(err=>{$('storage').textContent=err.message;notice(err.message)})
