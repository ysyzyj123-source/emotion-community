import {useEffect,useRef,useState} from 'react'
import * as echarts from 'echarts'
import request from '../api/request'
import {moods} from './MutualSupport'
import './evolution.css'

const kind={post:'发布原帖',owner:'楼主回应',peer:'他人回应',progress:'更新进展',checkin:'情绪回访'}
const source={vector:'语义向量',lexical:'词面估算',legacy:'历史数据估算'}
const fmt=n=>n==null?'暂无':n.toFixed(2)
const labels=['初始表达','最新文本','讨论氛围','时间衰减','多因素平滑']
const trend=n=>n==null?'证据不足':n>0?'表达转积极':n<0?'表达转消极':'表达变化较小'

function Plot({points}){
  const ref=useRef(null)
  const [index,select]=useState(points.length-1)
  useEffect(()=>{
    const chart=echarts.init(ref.current)
    const color=getComputedStyle(ref.current).color
    chart.setOption({
      color:['#309c85','#cb8946','#9474cd'],
      tooltip:{trigger:'axis',renderMode:'richText'},
      legend:{textStyle:{color},itemWidth:16,top:4},
      grid:{top:52,left:36,right:22,bottom:42},
      xAxis:{type:'category',data:points.map(p=>p.time.slice(5)),axisLabel:{color,hideOverlap:true}},
      yAxis:{type:'value',min:-1,max:1,interval:.5,axisLabel:{color},splitLine:{lineStyle:{color:'#859c9330'}}},
      series:['owner','support','value'].map((k,i)=>({
        name:['本人表达','社区支持','自评变化'][i],type:i===2?'scatter':'line',
        connectNulls:true,symbolSize:i===2?11:7,showAllSymbol:true,
        data:points.map(p=>i===2?(p.kind==='checkin'?p.value:null):p[k]??null)
      }))
    })
    chart.on('click',e=>select(e.dataIndex))
    const observer=new ResizeObserver(()=>chart.resize())
    observer.observe(ref.current)
    return ()=>{observer.disconnect();chart.dispose()}
  },[points])
  const point=points[index]||points.at(-1)
  return <>
    <div className="evo-plot" role="img" aria-label="按事件顺序排列的表达、支持和自评变化" ref={ref}/>
    <select aria-label="选择时间节点" value={index} onChange={e=>select(+e.target.value)}>
      {points.map((p,i)=><option key={i} value={i}>{p.time} · {kind[p.kind]}</option>)}
    </select>
    <p>{point.kind==='checkin'?moods[point.mood]||'跳过':('本人表达 '+fmt(point.owner)+' · 社区支持 '+fmt(point.support))}
      {point.source&&' · '+source[point.source]}{point.alpha!=null&&' · 更新权重 '+fmt(point.alpha)}
      {point.contribution!=null&&' · 支持贡献 '+fmt(point.contribution)}</p>
  </>
}

export function Evolution({id,revision,owner=false}){
  const [data,set]=useState(null),[error,fail]=useState(''),[tick,refresh]=useState(0)
  useEffect(()=>{
    let live=true
    fail('')
    request.get('/post/'+id+'/evolution').then(r=>{
      if(live&&r.data?.points?.length){
        const points=[...r.data.points,...r.data.feedback.map(f=>({...f,kind:'checkin'}))]
        points.sort((a,b)=>a.time.localeCompare(b.time))
        set({...r.data,points})
      }
    }).catch(()=>{if(live){set(null);fail('暂时无法读取趋势')}})
    return ()=>{live=false}
  },[id,revision,tick])
  async function share(row,value){
    try{
      await request.put('/post/'+id+'/evolution/share',{feedback_id:row.id,case_id:value?+value:null})
      refresh(x=>x+1)
    }catch{fail('分享设置未保存，请重试')}
  }
  if(!data)return error?<small>{error}</small>:null
  return <details className="evolution">
    <summary>{owner?'我的表达与回访':'情绪演化分析'} · {trend(data.direction)}</summary>
    <div className="evo-stats">
      <span>原始表达 <b>{fmt(data.initial)}</b></span>
      <span>最近表达 <b>{data.owner_count?fmt(data.owner):'暂无'}</b></span>
      <span>当前支持 <b>{fmt(data.support)}</b></span>
    </div>
    {data.flags.map(f=><p key={f}>{f}</p>)}
    <Plot points={data.points}/>
    <small>有效回应 {data.peer_count} 条 · 本人更新 {data.owner_count} 条 · 证据权重 {fmt(data.evidence)}（实验值）</small><br/>
    <small>横轴按互动顺序排列。支持值随时间衰减，历史点按当前可见互动重算。分值只反映文本和反馈，不能用于诊断。</small>
    {data.feedback.slice().reverse().map(f=><div key={f.id} className="evo-feedback">
      <span>{f.time} · {moods[f.mood]||'跳过'} {f.helpful==null?'':f.helpful?' · 有帮助':' · 暂时没有帮助'}{f.needs_help?' · 仍需支持':''}</span>
      {owner&&f.mood!=='skip'&&(data.cases?.length>0||f.case_id)&&<select aria-label={'分享回访 '+f.time} value={f.case_id||''} onChange={e=>share(f,e.target.value)}>
        <option value="">仅自己可见</option>
        {f.case_id&&!data.cases.some(c=>c.id===f.case_id)&&<option value={f.case_id}>会话已关闭</option>}
        {data.cases.map(c=><option key={c.id} value={c.id}>将此回访与原帖分享给{c.name}</option>)}
      </select>}
    </div>)}
    {error&&<p role="alert">{error}</p>}
  </details>
}

export function SharedEvolution({revision}){
  const [rows,set]=useState([])
  useEffect(()=>{
    let live=true
    request.get('/post/evolution/shared').then(r=>{if(live&&Array.isArray(r.data))set(r.data)}).catch(()=>{if(live)set([])})
    return ()=>{live=false}
  },[revision])
  const [filter,choose]=useState('all')
  const unique=rows.filter((r,i)=>rows.findIndex(t=>t.post_id===r.post_id)===i)
  return unique.length?<section><h3>学生分享的回访</h3>
    <select aria-label="筛选分享的回访" value={filter} onChange={e=>choose(e.target.value)}>
      <option value="all">全部</option><option value="conflict">表达与反馈方向相反</option>
      <option value="needs_help">仍需支持</option><option value="worse">自评更难受</option>
    </select>
    {unique.filter(r=>filter==='all'||(filter==='worse'?r.mood==='worse':r[filter])).map(r=><div key={r.post_id}>
    <strong>{r.title}</strong><Evolution id={r.post_id} revision={revision}/>
  </div>)}</section>:null
}

export function Evaluation({revision}){
  const [data,set]=useState(null)
  useEffect(()=>{
    let live=true
    request.get('/post/evolution/evaluation').then(r=>{if(live&&r.data?.groups)set(r.data)}).catch(()=>{if(live)set(null)})
    return ()=>{live=false}
  },[revision])
  if(!data)return null
  const rows=Object.entries(data.groups).map(([k,v],i)=>[k+' '+labels[i],v.n,v.accuracy,v.macro_f1,v.mae,v.recall])
  const header=['对照方法','样本数','方向准确率','Macro-F1','变化编码MAE','下降召回率']
  function download(){
    const blob=new Blob(['\ufeff',[header,...rows].map(r=>r.join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'})
    const a=document.createElement('a')
    a.href=URL.createObjectURL(blob);a.download='Empathia-'+data.version+'.csv';a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),1000)
  }
  return <details className="evolution"><summary>情绪演化算法对照 · {data.common} 组可比回访</summary>
    <p>自愿纳入 {data.total} 条，每帖每阶段只取首次回访。五组均有预测时才参与对照，排除演示及创作帖。</p>
    {data.common>0&&<><div className="evo-table"><table><thead><tr>{header.map(h=><th key={h}>{h}</th>)}</tr></thead>
      <tbody>{rows.map(row=><tr key={row[0]}>{row.map((x,i)=><td key={i}>{x??'—'}</td>)}</tr>)}</tbody></table></div>
      <button onClick={download}>导出汇总 CSV</button></>}
  </details>
}
