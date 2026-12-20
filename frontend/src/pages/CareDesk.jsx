import {Link} from 'react-router-dom'
import {useState} from 'react'
import {day,summary} from './care'
import './care.css'

export function Desk({cases,bookings,open,appointments}){
  const s=summary(cases,bookings,Date.now())
  const tasks=[...s.pending,...s.unread].sort((a,b)=>Date.parse(a.updated)-Date.parse(b.updated))
  return <section className="support-card care-desk">
    <h3>今日待办</h3>
    <div className="care-row">
      <span>待回应 {s.pending.length}</span><span>未读会话 {s.unread.length}</span>
      <button onClick={appointments}>待确认预约 {s.requests.length} · 今日已约 {s.today.length}</button>
      <Link to="/warning?filter=review">人工复核</Link>
    </div>
    {tasks.length>0&&<div className="care-row">{tasks.map(c=><button key={c.id} onClick={()=>open(c.id)}>{c.student} · {s.late.includes(c)?<strong>等待已满24小时</strong>:c.status==='active'?'新消息':'待回应'}</button>)}</div>}
    <div className="care-row"><span>累计结束 {s.closed} 次</span><span>收到评价 {s.count} 次</span><span>平均评分 {s.average?s.average+' / 5':'暂无'}</span></div>
  </section>
}

export function Calendar({slots,bookings,date,choose}){
  const today=day(Date.now())
  const [month,setMonth]=useState(today.slice(0,7))
  const start=new Date(month+'-01T00:00:00Z')
  const shift=n=>{start.setUTCMonth(start.getUTCMonth()+n);setMonth(start.toISOString().slice(0,7));choose('')}
  const count=new Date(Date.UTC(start.getUTCFullYear(),start.getUTCMonth()+1,0)).getUTCDate()
  const active=bookings.filter(b=>['pending','confirmed'].includes(b.status))
  return <section className="support-card care-desk">
    <div className="care-row"><button onClick={()=>shift(-1)}>上月</button><b>{month} · 北京时间</b><button onClick={()=>shift(1)}>下月</button><button onClick={()=>{setMonth(today.slice(0,7));choose(today)}}>今天</button><button onClick={()=>choose('')}>全部记录</button></div>
    <div className="care-month">{Array.from('一二三四五六日',v=><small key={v}>{v}</small>)}
      {Array.from({length:count},(_,i)=>{
        const d=month+'-'+String(i+1).padStart(2,'0')
        const n=active.filter(b=>day(b.starts_at)===d).length
        const free=slots.filter(s=>s.available&&day(s.starts_at)===d).length
        return <button key={d} aria-pressed={date===d} style={i===0?{gridColumnStart:start.getUTCDay()||7}:undefined} onClick={()=>choose(d===date?'':d)}>
          {i+1}{d===today?' 今':''}<small>{n?'约'+n+' ':''}{free?'空'+free:''}</small>
        </button>
      })}
    </div>
  </section>
}

export function Timeline({item,fmt,status}){
  return <details className="care-log"><summary>关怀时间线 · {status}</summary><ol>
    <li>{fmt(item.created)} · {item.origin==='request'?'学生发起求助':'教师邀请'}</li>
    {item.messages.map(m=><li key={m.id}>{fmt(m.created)} · {m.sender==='teacher'?'教师回复':'学生留言'}</li>)}
    <li>{fmt(item.updated)} · 最后更新，当前{status}{item.rating!=null?' · 已评价':''}</li>
  </ol></details>
}
