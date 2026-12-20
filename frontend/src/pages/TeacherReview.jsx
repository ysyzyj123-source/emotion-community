import {formatBeijing} from '../time'
import {useState,useRef} from 'react'
import request from '../api/request'
import './teacher-application.css'
const labels={pending:'待审核',approved:'已通过',rejected:'已驳回'}
const mail={none:'',pending:'待发送',sending:'发送中',sent:'邮件已发送',failed:'邮件发送失败'}
function Row({item,refresh}){
  const [remark,setRemark]=useState(item.remark||''),[busy,setBusy]=useState(false),[error,setError]=useState('')
  const lock=useRef(false)
  async function review(action){
    if(lock.current)return
    if(action!=='retry'&&!confirm(action==='approve'?'确认通过认证并创建教师账号？':'确认驳回该申请？'))return
    lock.current=true;setBusy(true);setError('')
    try{
      await request.put('/admin/manage/teacher-applications/'+item.id,{action,remark},{timeout:90000})
      refresh()
    }catch(e){setError(e.response?.data?.msg||'操作未确认，请刷新核对审核和邮件状态')}
    finally{lock.current=false;setBusy(false)}
  }
  return <article>
    <div className="ops-line"><strong>{item.name}</strong><span>{labels[item.status]}</span></div>
    <p>{item.institution} · {item.qualification}</p>
    <small>{item.created&&formatBeijing(item.created)}</small>
    <details open={item.status==='pending'?true:undefined}>
      <summary>申请详情</summary>
      <dl><dt>联系邮箱</dt><dd>{item.email}</dd><dt>个人履历</dt><dd>{item.resume}</dd>
        {item.job_no&&<><dt>教师工号</dt><dd>{item.job_no}</dd></>}
        {item.status!=='pending'&&<><dt>审核意见</dt><dd>{item.remark||'—'}</dd><dt>通知状态</dt><dd className={item.mail_status==='failed'?'mail-error':''}>{mail[item.mail_status]}</dd></>}
      </dl>
      {item.status==='pending'?<>
        <textarea aria-label="审核意见" placeholder="审核意见（选填）" value={remark} onChange={e=>setRemark(e.target.value)} maxLength={500} disabled={busy}/>
        <div className="review-actions"><button className="primary" disabled={busy} onClick={()=>review('approve')}>{busy?'处理中…':'同意'}</button><button disabled={busy} onClick={()=>review('reject')}>驳回</button></div>
      </>:item.mail_status!=='sent'&&<button disabled={busy} onClick={()=>review('retry')}>{busy?'发送中…':'重试发送邮件'}</button>}
      {error&&<p className="mail-error" role="alert">{error}</p>}
    </details>
  </article>
}
export default function TeacherReview({data,refresh,status,filter,page,pages,go}){
  return <section className="teacher-review">
    <div className="ops-line"><strong>待审核 {data.pending} 人</strong><select aria-label="审核状态" value={status} onChange={e=>{filter(e.target.value);go(1)}}><option value="">全部</option>{Object.entries(labels).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></div>
    {!data.items.length&&<p className="ops-empty">暂无申请</p>}
    {data.items.map(item=><Row key={item.id} item={item} refresh={refresh}/>)}
    {pages>1&&<div className="ops-line"><button disabled={page<=1} onClick={()=>go(page-1)}>上一页</button>{page} / {pages}<button disabled={page>=pages} onClick={()=>go(page+1)}>下一页</button></div>}
  </section>
}
