import mark from '../assets/empathia-logo.png'
import {useEffect,useState} from 'react'
import request from '../api/request'
import './wellbeing.css'
import DiscussionIcon from '../components/DiscussionIcon'
const TYPES={hug:'拥抱',listen:'倾听',encourage:'鼓励',resonate:'共鸣',company:'陪伴'}
export default function HugActions({postId,own}) {
  const [data,setData]=useState(null)
  const [busy,setBusy]=useState(false)
  const [pulse,setPulse]=useState(0)
  const [error,setError]=useState('')
  useEffect(()=>{
    let active=true
    request.get('/wellbeing/hugs/'+postId).then(r=>{if(active)setData(r.data)})
      .catch(()=>{if(active)setError('匿名关怀暂不可用')})
    return ()=>{active=false}
  },[postId])
  async function send(kind) {
    setBusy(true);setError('')
    try {
      const path='/wellbeing/hugs/'+postId
      const r=await (data.mine===kind?request.delete(path):request.put(path,{kind}))
      if(kind==='hug' && data.mine!==kind) setPulse(v=>v+1)
      setData(r.data)
    }catch(e){setError(e.response?.data?.msg||'操作失败')}finally{setBusy(false)}
  }
  return <section aria-label="匿名拥抱"><div className="hug-actions"><strong>匿名关怀</strong>
    {pulse>0 && <img key={pulse} className="hug-pulse" src={mark} alt="" aria-hidden="true"/>}
    {data&&Object.entries(TYPES).map(([key,label])=><button key={key} disabled={busy||own} aria-pressed={data.mine===key} title={label} aria-label={label+' '+(data.counts[key]||0)} onClick={()=>send(key)}><DiscussionIcon name={key}/><span>{label}</span><b>{data.counts[key]||0}</b></button>)}
    {data&&!own&&<small>再次点击可撤销，不公开发送者。</small>}</div>{error&&<p role="alert">{error}</p>}</section>
}

