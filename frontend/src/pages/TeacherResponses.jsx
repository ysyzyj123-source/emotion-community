import {formatBeijing} from '../time'
import {useEffect,useState} from 'react'
import request from '../api/request'
import './support.css'
export default function TeacherResponses({postId,role}){
  const [items,setItems]=useState([])
  const [draft,setDraft]=useState('')
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [rev,setRev]=useState(0)
  useEffect(()=>{
    let active=true
    request.get('/support/responses/'+postId).then(r=>{if(active)setItems(r.data.items)}).catch(e=>{if(active)setError(e.response?.data?.msg||'加载专业回应失败')})
    return()=>{active=false}
  },[postId,rev])
  async function act(fn){
    setBusy(true);setError('')
    try{await fn();setRev(v=>v+1)}catch(e){setError(e.response?.data?.msg||'操作失败')}finally{setBusy(false)}
  }
  if(!items.length&&role!=='teacher'&&!error)return null
  return <section className="teacher-responses" aria-label="教师专业回应">
    <h3>教师专业回应（{items.length}）</h3>
    {error&&<p role="alert">{error}</p>}
    {items.map(r=><article key={r.id}><span className="teacher-badge">认证心理辅导老师 · {r.teacher}</span><p className="support-text">{r.content}</p><small>{formatBeijing(r.created)}</small>{r.can_delete&&<button disabled={busy} onClick={()=>{if(confirm('删除此公开回应？'))act(()=>request.delete('/support/responses/item/'+r.id))}}>删除</button>}</article>)}
    {role==='teacher'&&<form onSubmit={e=>{e.preventDefault();act(async()=>{await request.post('/support/responses/'+postId,{content:draft});setDraft('')})}}>
      <textarea maxLength={3000} required rows={4} value={draft} onChange={e=>setDraft(e.target.value)} aria-label="教师专业回应" placeholder="以认证老师身份发布公开建议，请勿披露学生个人身份或私密信息。"/>
      <button disabled={busy||!draft.trim()}>发布专业回应</button></form>}
  </section>
}
