import {useEffect,useState} from 'react'
import request from '../api/request'
import './management.css'

const tabs = {reports:'举报',users:'学生',posts:'帖子',replies:'回复',categories:'板块',points:'积分',logs:'操作日志'}
const urls = {users:'users',posts:'posts/audit',points:'config/points'}
const labels = {reports:['待处理','已处理'],users:['停用','启用'],categories:['停用','启用'],posts:['隐藏','显示'],replies:['隐藏','显示']}

export default function AdminPanel(){
  const [tab,select]=useState('reports')
  const [page,go]=useState(1)
  const [keyword,search]=useState('')
  const [status,filter]=useState('')
  const [data,set]=useState({})
  const [stats,board]=useState({})
  const [message,show]=useState('')
  const [revision,reload]=useState(0)
  const [busy,lock]=useState(false)
  useEffect(()=>{
    let live=true
    set({})
    Promise.all([request.get('/admin/'+(urls[tab]||'manage/'+tab),{params:{page,keyword,status}}),
      request.get('/admin/stats/board')]).then(([list,summary])=>{
      if(!live)return
      if(page>1&&!list.data.items?.length){go(page-1);return}
      set(list.data)
      board(summary.data)
    }).catch(e=>{if(live)show(e.response?.data?.msg||'加载失败，请重试')})
    return ()=>{live=false}
  },[tab,page,keyword,status,revision])
  async function change(row,body){
    if(busy)return
    const path = ['users','posts'].includes(tab)?tab+'/'+row.id+'/status':'manage/'+tab+'/'+(row.action||row.id)
    lock(true)
    try{
      await request.put('/admin/'+path,body)
      show('已保存')
      reload(x=>x+1)
    }catch(e){show(e.response?.data?.msg||'保存失败')}
    finally{lock(false)}
  }
  const rows=data.rules||data.items
  return <section className="management">
    <h2>社区管理</h2>
    <p>学生 {stats.users?.total}　正常帖子 {stats.posts?.active}　待处理预警 {stats.warnings?.pending}　待处理举报 {stats.reports_pending}</p>
    <nav>{Object.entries(tabs).map(([key,name])=><button key={key} aria-pressed={tab===key}
      onClick={()=>{select(key);go(1);search('');filter('');show('')}}>{name}</button>)}</nav>
    {tab!=='points'?<div><input aria-label="关键词" placeholder="搜索当前列表" value={keyword}
      onChange={e=>{search(e.target.value);go(1)}}/>
      {labels[tab]&&<select aria-label="状态" value={status} onChange={e=>{filter(e.target.value);go(1)}}>
        <option value="">全部状态</option>{labels[tab].map((v,i)=><option key={i} value={i}>{v}</option>)}</select>}</div>
      :<p>每 {data.level_step} 分升一级，调整仅影响后续奖励。</p>}
    <output>{message}</output>
    {!rows?'加载中…':!rows.length?'暂无记录':rows.map(r=><article key={(r.id||r.action)+'-'+revision+'-'+tab}>
      <strong>{r.id&&'#'+r.id+' '}{r.nickname||r.title||r.label}</strong>
      <small> {r.create_time} {labels[tab]?.[r.status]} {r.resolution==='hide'?'已隐藏':r.resolution==='dismiss'?'已驳回':''}</small>
      {tab==='users'&&<p>{r.student_no} · Lv.{r.level} · {r.points} 分</p>}
      {tab==='posts'&&<p>{r.author} · {r.category} · {r.emergency}</p>}
      {r.content&&<p>{r.content}</p>}
      {r.evidence&&<blockquote>{r.evidence}</blockquote>}
      {tab==='reports'&&!r.status&&<><button disabled={busy} onClick={()=>change(r,{decision:'dismiss'})}>驳回</button>
        <button disabled={busy} onClick={()=>confirm('隐藏被举报内容并结案？')&&change(r,{decision:'hide'})}>隐藏并结案</button></>}
      {labels[tab]&&tab!=='reports'&&<button disabled={busy} onClick={()=>change(r,{status:1-r.status})}>{labels[tab][1-r.status]}</button>}
      {['categories','points'].includes(tab)&&<form onSubmit={e=>{e.preventDefault();change(r,{status:r.status,[r.action?'points':'sort']:Number(e.target.valueInput.value)})}}>
        <label>{r.action?'奖励':'排序'} <input type="number" required min="0" max={r.action?100:9999} name="valueInput" defaultValue={r.points??r.sort}/></label>
        <button disabled={busy}>保存</button></form>}
    </article>)}
    {data.total>0&&<footer><button disabled={page===1} onClick={()=>go(page-1)}>上一页</button>
      {page} / {Math.ceil(data.total/20)} · 共 {data.total} 条
      <button disabled={page*20>=data.total} onClick={()=>go(page+1)}>下一页</button></footer>}
  </section>
}
