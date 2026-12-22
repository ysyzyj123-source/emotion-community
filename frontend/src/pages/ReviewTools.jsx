import {useEffect,useRef,useState} from 'react'
import request from '../api/request'
import './reviewTools.css'

function Score({label,value,min,max,busy,save}){
  const [editing,setEditing]=useState(false)
  const [draft,setDraft]=useState('')
  return <div className="score-row"><span>{label}</span>
    {editing?<form onSubmit={async e=>{
      e.preventDefault()
      if(await save(Number(draft)))setEditing(false)
    }}>
      <input type="number" step="any" required aria-label={label} min={min} max={max} value={draft} onChange={e=>setDraft(e.target.value)}/>
      <button disabled={busy}>保存</button>
      <button type="button" onClick={()=>setEditing(false)}>取消</button>
    </form>:<><b>{value??'未评分'}</b><button onClick={()=>{setDraft(value??'');setEditing(true)}}>重评</button></>}
  </div>
}

export function ScorePanel({id,replyId,onSaved}){
  const [data,set]=useState(null),[msg,notice]=useState(''),[busy,lock]=useState(false)
  const url='/post/'+id+'/scores'
  useEffect(()=>{
    let live=true
    request.get(url).then(r=>{if(live)set(r.data)}).catch(()=>{if(live)notice('评分暂不可用')})
    return ()=>{live=false}
  },[url])
  const save=(reply_id,previous)=>async value=>{
    if(busy)return false
    lock(true)
    try{
      const r=await request.put(url,{reply_id,previous,value})
      set(r.data);notice('已保存人工评分');onSaved?.()
      return true
    }catch(e){notice(e.response?.data?.msg||'保存失败');return false}
    finally{lock(false)}
  }
  const rows=data?.replies.filter(r=>!replyId||r.id===replyId)||[]
  return <section className="staff-tools">
    {data&&<>
      <Score label="帖子情感值（−10 至 10）" min={-10} max={10} value={data.value} busy={busy} save={save(null,data.value)}/>
      {!!rows.length&&<details open={!!replyId}><summary>评论阳光值（0 至 1） · {rows.length} 条</summary>
      {rows.map(r=><Score key={r.id} label={'#'+r.id+' '+(r.text||'附件评论')} value={r.value} min={0} max={1} busy={busy} save={save(r.id,r.value)}/>)}</details>}
    </>}
    <div role="status">{msg}</div>
  </section>
}

const token=()=>Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-')
export function GrantPanel({user,refresh}){
  const [data,set]=useState(null),[msg,notice]=useState(''),[busy,lock]=useState(false)
  const receipt=useRef(token())
  const url='/admin/users/'+user.id+'/rewards'
  useEffect(()=>{request.get(url).then(r=>set(r.data)).catch(()=>notice('账号详情加载失败'))},[url])
  async function adjust(e){
    e.preventDefault()
    const form=e.currentTarget
    const points=Number(form.elements.points.value),credits=Number(form.elements.credits.value)
    if(!Number.isInteger(points)||!Number.isInteger(credits))return notice('请填写整数修改量')
    if(!points&&!credits)return notice('请填写修改的数量（正数增加，负数扣除）')
    const signed=(v,unit)=>`${v>=0?'+':''}${v} ${unit}`
    if(busy||!window.confirm('确认将 '+user.nickname+' 的积分修改为 '+signed(points,'分')+'、认可修改为 '+signed(credits,'次')+'？'))return
    lock(true)
    try{
      const r=await request.post(url,{points,credits,token:receipt.current})
      receipt.current=token();set(r.data);form.reset();refresh();notice('修改成功')
    }catch(err){notice(err.response?.data?.msg||'请先核对余额再重试')}
    finally{lock(false)}
  }
  return <section className="staff-tools">{data&&<>
    <p>账号 #{user.id} · 等级 {data.level} · 公开帖 {data.posts} · 可见回复 {data.replies}</p>
    <p>积分 {data.points} · 可用认可 {data.credits} · 累计认可 {data.earned}</p>
    <p>互助称号　{data.titles.join('、')||'暂无'}</p>
    <form onSubmit={adjust}><label>修改积分 <input name="points" type="number" step="1" min="-10000" max="10000" defaultValue="0" title="正数增加，负数扣除"/></label>
    <label>修改认可 <input name="credits" type="number" step="1" min="-100" max="100" defaultValue="0" title="正数增加，负数扣除"/></label>
    <button disabled={busy} className="primary">修改</button></form>
  </>}<div role="status">{msg}</div></section>
}
