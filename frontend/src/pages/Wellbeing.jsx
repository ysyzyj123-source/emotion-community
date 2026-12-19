import Breathing from './Breathing'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import request from '../api/request'
import './wellbeing.css'

export const WEATHER = {sunny:'☀ 晴天', partly:'⛅ 晴间多云', cloudy:'☁ 阴天', rain:'🌧 小雨', storm:'⛈ 暴雨'}
const TABS = {calendar:'情绪日历', diary:'情绪树洞', letters:'时光信箱', favorites:'温暖收藏夹'}
const dateKey = d => [d.getFullYear(), String(d.getMonth()+1).padStart(2,'0'), String(d.getDate()).padStart(2,'0')].join('-')
const chinaToday = () => new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai'}).format(new Date())
const addDays = (key,n) => { const d=new Date(key+'T12:00:00'); d.setDate(d.getDate()+n); return dateKey(d) }

export default function Wellbeing() {
  const [params, setParams] = useSearchParams()
  const tab = Object.hasOwn(TABS,params.get('tab')) ? params.get('tab') : 'calendar'
  const today = chinaToday()
  const [day,setDay] = useState(today)
  const [month,setMonth] = useState(today.slice(0,7))
  const [rows,setRows] = useState([])
  const [items,setItems] = useState([])
  const [draft,setDraft] = useState('')
  const [analyze,setAnalyze] = useState(false)
  const [folder,setFolder] = useState('')
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [notice,setNotice] = useState('')
  const [revision,setRevision] = useState(0)
  const [loading,setLoading] = useState(true)
  const [windowDays,setWindowDays] = useState(30)
  const first = month+'-01'
  const date = new Date(first+'T12:00:00')
  const days = new Date(date.getFullYear(),date.getMonth()+1,0).getDate()
  const last = month+'-'+String(days).padStart(2,'0')
  const current = rows.find(r=>r.day===day)
  const selected = rows.find(r=>r.day===today)
  useEffect(()=>{
    let active=true
    setLoading(true); setError('')
    const getMoods = (start,end) => request.get('/wellbeing/moods',{params:{start,end}})
    const p = tab==='calendar'
      ? Promise.all([getMoods(first,last),getMoods(addDays(today,-29),today)]).then(results=>{
        const merged=new Map(results.flatMap(r=>r.data.items).map(r=>[r.day,r]))
        return {data:{items:[...merged.values()].sort((a,b)=>a.day.localeCompare(b.day))}}
      })
      : tab==='diary' ? getMoods(addDays(last,-365),last) : request.get('/wellbeing/'+tab)
    p.then(({data})=>{
      if(!active)return
      if(tab==='calendar'||tab==='diary')setRows(data.items)
      else setItems(data.items)
    }).catch(e=>{if(active)setError(e.response?.data?.msg||'加载失败，请重试')})
      .finally(()=>{if(active)setLoading(false)})
    return ()=>{active=false}
  },[tab,month,revision,today])
  useEffect(()=>{setDraft(current?.diary||'');setAnalyze(false)},[day,current?.diary])
  async function act(fn, message='已保存') {
    if(busy)return
    setBusy(true);setError('');setNotice('')
    try { await fn();setNotice(message);setRevision(n=>n+1);window.dispatchEvent(new Event('profile-update')) }
    catch(e){setError(e.response?.data?.msg||'操作失败，请重试')}
    finally{setBusy(false)}
  }
  function changeMonth(n) {
    const d=new Date(date.getFullYear(),date.getMonth()+n,1)
    const key=dateKey(d).slice(0,7)
    setMonth(key);setDay(key===today.slice(0,7)?today:key+'-01')
  }
  function weather(r,key) {
    return act(()=>request.put('/wellbeing/moods/'+r,{weather:key}))
  }
  const picker=(d,value)=> <div className="weather-picker">{Object.entries(WEATHER).map(([key,name])=>
    <button key={key} disabled={busy||loading||d>today} data-weather={key} aria-pressed={value===key} onClick={()=>weather(d,value===key?null:key)}>{name}</button>)}</div>
  const monthRows=rows.filter(r=>r.day.startsWith(month)&&r.weather)
  const recent=Array.from({length:windowDays},(_,i)=>{const d=addDays(today,i+1-windowDays);return {day:d,weather:rows.find(r=>r.day===d)?.weather}})
  return <section className="wellbeing">
    <header><div><h2>心灵空间</h2><p>记录自己的感受，收藏生活中的温暖。</p></div><span>私人记录仅本人可见</span></header>
    <nav aria-label="心灵空间栏目">{Object.entries(TABS).map(([key,name])=><button key={key} aria-pressed={tab===key}
      onClick={()=>{setNotice('');setParams({tab:key});if(key==='diary'){setMonth(today.slice(0,7));setDay(today)}}}>{name}</button>)}</nav>
    {error&&<p role="alert" className="well-error">{error} <button onClick={()=>setRevision(n=>n+1)}>重试</button></p>}
    {notice&&<p role="status">{notice}</p>}
    {loading&&<p>加载中…</p>}
    {tab==='calendar'&&<>
      <section className="well-card mood-today"><h3>今日心情天气</h3><p>今天的心情像什么天气？</p>{picker(today,selected?.weather)}</section>
      <div className="well-grid"><section className="well-card">
        <div className="well-row"><button onClick={()=>changeMonth(-1)}>上一月</button><h3>{month}</h3><button disabled={month>=today.slice(0,7)} onClick={()=>changeMonth(1)}>下一月</button></div>
        <div className="calendar-grid">{['一','二','三','四','五','六','日'].map(x=><small key={x}>{x}</small>)}
          {Array.from({length:(date.getDay()+6)%7},(_,i)=><span key={'blank'+i}/>)}
          {Array.from({length:days},(_,i)=>{const d=month+'-'+String(i+1).padStart(2,'0'), r=rows.find(x=>x.day===d)
            return <button key={d} disabled={d>today||loading} data-weather={r?.weather} aria-pressed={day===d} onClick={()=>setDay(d)} aria-label={d+' '+(WEATHER[r?.weather]||'未记录')}><span>{i+1}</span><small>{WEATHER[r?.weather]?.split(' ')[0]|| (r?.diary?'•':'—')}</small></button>})}
        </div>
        <h3>{day}</h3>{picker(day,current?.weather)}
        {current?.ai_label&&<p>树洞情感参考：{current.ai_label}（以你手动选择的天气为准）</p>}
        <button onClick={()=>setParams({tab:'diary'})}>写下或查看这天的树洞</button>
      </section><section className="well-card"><h3>月度心情报告</h3><p>本月记录 {monthRows.length} 天</p>
        {Object.entries(WEATHER).map(([k,v])=>{const n=monthRows.filter(r=>r.weather===k).length;return <div className="well-bar" key={k}><span>{v}</span><meter min="0" max={Math.max(1,monthRows.length)} value={n}/><b>{n} 天</b></div>})}
        <h3>近期心情变化</h3><div className="well-row"><button aria-pressed={windowDays===7} onClick={()=>setWindowDays(7)}>7 天</button><button aria-pressed={windowDays===30} onClick={()=>setWindowDays(30)}>30 天</button></div>
        <div className="well-trend">{recent.map(r=><div key={r.day} data-weather={r.weather}><small>{r.day.slice(5)}</small><span>{WEATHER[r.weather]||"未记录"}</span></div>)}</div>
        {!recent.some(r=>r.weather)&&<p>暂无近期记录。</p>}
      </section></div>
      <Breathing/>
    </>}
    {tab==='diary'&&<><section className="well-card"><h3>给自己留一点空间</h3><label>日期 <input type="date" value={day} max={today} onChange={e=>{if(e.target.value){setDay(e.target.value);setMonth(e.target.value.slice(0,7))}}}/></label>
      {picker(day,current?.weather)}
      <form onSubmit={e=>{e.preventDefault();act(()=>request.put('/wellbeing/moods/'+day,{diary:draft,analyze}, {timeout:25000}))}}>
        <textarea disabled={loading||busy} aria-label="私人日记" placeholder="想说什么，都可以写下来…" rows={8} maxLength={5000} value={draft} onChange={e=>setDraft(e.target.value)} required/>
        <label><input type="checkbox" checked={analyze} onChange={e=>setAnalyze(e.target.checked)}/> 使用现有情感分析服务（可选，仅供自己参考）</label>
        {current?.ai_label&&<p>上次分析：{current.ai_label}</p>}
        <div className="well-row"><button disabled={busy||loading||!draft.trim()}>保存树洞</button>{current?.diary&&<button type="button" disabled={busy} onClick={()=>{if(confirm('删除这天的日记？心情天气会保留。'))act(()=>request.delete('/wellbeing/moods/'+day),'已删除')}}>删除日记</button>}</div>
      </form></section><section className="well-card"><h3>历史记录</h3>{rows.filter(r=>r.diary).reverse().map(r=><article key={r.day}><button onClick={()=>{setDay(r.day);setMonth(r.day.slice(0,7))}}>{r.day}　查看 / 编辑</button><p>{r.diary.slice(0,100)}</p></article>)}</section></>}
    {tab==='letters'&&<><section className="well-card"><h3>写给未来的自己</h3><form onSubmit={e=>{e.preventDefault();const form=e.currentTarget;const data=Object.fromEntries(new FormData(form));act(async()=>{await request.post('/wellbeing/letters',data);form.reset()},'信件已封存')}}>
      <label>开启日期 <input type="date" name="open_day" min={addDays(today,1)} required/></label>
      <input name="title" placeholder="信件标题" maxLength={100} required/><textarea name="content" placeholder="想对未来的自己说些什么？" rows={7} maxLength={5000} required/>
      <button disabled={busy}>封存信件</button></form><p>到期前无法查看正文，到期后登录将收到站内提醒。</p></section>
      <section className="well-card"><h3>我的信箱</h3>{!items.length&&!loading&&<p>还没有信件</p>}{items.map(r=><article key={r.id}><h4>{r.opened?r.title:'🔒 封存中的信件'}</h4><p>{r.open_day} · {r.opened?'可开启':'等待开启'}</p>{r.opened&&<details><summary>开启信件</summary><p className="well-text">{r.content}</p></details>}<button disabled={busy} onClick={()=>{if(confirm('永久删除这封信？'))act(()=>request.delete('/wellbeing/letters/'+r.id),'已删除')}}>删除</button></article>)}</section></>}
    {tab==='favorites'&&<section className="well-card"><h3>温暖收藏夹</h3><label>分类 <select value={folder} onChange={e=>setFolder(e.target.value)}><option value="">所有分类</option>{[...new Set(items.map(r=>r.folder))].map(f=><option key={f}>{f}</option>)}</select></label>
      {!items.length&&!loading&&<p>在社区评论下点击「温暖收藏」，就能在这里再次找到它。</p>}
      {items.filter(r=>!folder||r.folder===folder).map(r=><article key={r.reply_id}><small>{r.folder}</small><h4>{r.title}</h4><p className="well-text">{r.content}</p>{r.post_id&&<Link to={'/post/'+r.post_id+'#reply-'+r.reply_id}>查看原评论</Link>}<div className="well-row">{r.post_id&&<button disabled={busy} onClick={()=>{const f=prompt('分类名称',r.folder);if(f?.trim())act(()=>request.put('/wellbeing/favorites/'+r.reply_id,{folder:f}))}}>移动分类</button>}<button disabled={busy} onClick={()=>act(async()=>{await request.delete('/wellbeing/favorites/'+r.reply_id);setFolder('')},'已取消收藏')}>取消收藏</button></div></article>)}</section>}
  </section>
}
