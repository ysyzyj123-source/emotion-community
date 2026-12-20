import {formatBeijing} from '../time'
import './model-center.css'
import {useState,useEffect,useRef} from 'react'
import * as echarts from 'echarts'
import request from '../api/request'

function Plot({lines,unit}){
  const ref=useRef()
  useEffect(()=>{
    const chart=echarts.init(ref.current)
    const observer=new ResizeObserver(()=>chart.resize())
    observer.observe(ref.current)
    chart.setOption({color:['#36a387','#4688cd','#d09744','#be7091'],tooltip:{trigger:'axis',renderMode:'richText'},
      grid:{left:12,right:20,bottom:12,top:44,containLabel:true},
      legend:{type:'scroll',textStyle:{color:getComputedStyle(ref.current).color}},
      xAxis:{type:unit==='step'?'value':'time',axisLabel:{color:'#81938c'}},
      yAxis:{type:'value',scale:true,axisLabel:{color:'#81938c'}},
      series:Object.entries(lines).map(([name,data])=>({name,type:'line',data,showSymbol:true,symbolSize:5,connectNulls:false}))})
    return ()=>{observer.disconnect();chart.dispose()}
  },[lines,unit])
  return <div style={{height:240,minWidth:0}} ref={ref}/>
}

function Audit({history}){
  const keys=Object.keys(history.curves)
  const [curve,select]=useState(keys.find(k=>k.includes('v3_multidomain')&&k.endsWith('/ loss'))||keys[0])
  const [page,go]=useState(1),[feedback,setFeedback]=useState(null)
  const [check,result]=useState(null)
  useEffect(()=>{
    let live=true
    setFeedback(null)
    request.get('/admin/models/feedback',{params:{page}}).then(r=>{if(live)setFeedback(r.data)}).catch(()=>{if(live)setFeedback(false)})
    return ()=>{live=false}
  },[page])
  async function verify(){
    result('busy')
    try{result((await request.get('/admin/models/integrity',{timeout:120000})).data)}
    catch{result('failed')}
  }
  return <>
    <h3>版本与冻结校验</h3>
    <article>基线 7dffc09 · 2026-12-20 <button disabled={check==='busy'} onClick={verify}>{check==='busy'?'校验中…':'校验本地文件'}</button>
      {check==='failed'&&<p role="alert">校验失败，请重试</p>}
      {check?.total&&<p role="status">{check.total-check.changed.length} / {check.total} 项一致 {check.changed.join('、')}</p>}
      <p>风险　v3_multidomain → v3_multidomain_attention_v2</p>
      <p>回复　v1 → reply_linear_v3</p>
      <p>话题　topic_fusion_v3_human_lr　·　检索　hybrid_search_v1</p>
    </article>
    <h3>历史训练曲线</h3>
    {curve?<><select aria-label="训练记录" style={{maxWidth:'100%'}} value={curve} onChange={e=>select(e.target.value)}>{keys.map(k=><option key={k}>{k}</option>)}</select>
      <Plot unit="step" lines={{[curve.endsWith('eval_loss')?'验证损失':'训练损失']:history.curves[curve]}}/></>:<p>暂无训练日志</p>}
    <h3>人工复核记录</h3>
    {feedback===false?'读取失败，请刷新':!feedback?'加载中…':!feedback.total?'暂无记录':<>
      {feedback.items.map((r,i)=><article key={i}><small>{r.time&&formatBeijing(r.time)} · {r.model_version||'版本未记录'}</small>
        <p>{['sentiment','emergency','topic'].map((k,j)=>r['actual_'+k]&&<span key={k}>{['情感','风险','话题'][j]} {r['pred_'+k]||'—'} → {r['actual_'+k]}　</span>)}</p></article>)}
      <button disabled={page===1} onClick={()=>go(page-1)}>上一页</button> {page} / {Math.ceil(feedback.total/10)} <button disabled={page*10>=feedback.total} onClick={()=>go(page+1)}>下一页</button>
    </>}
  </>
}

function Live({initial}){
  const [samples,append]=useState(()=>[{t:Date.now(),rows:initial}])
  const [error,fail]=useState(false)
  useEffect(()=>{
    let live=true,timer
    async function poll(){
      try{if(!document.hidden){
        const r=await request.get('/admin/manage/models',{params:{live:1}})
        if(live){append(s=>[...s.slice(-59),{t:Date.now(),rows:r.data.services}]);fail(false)}
      }}catch{if(live)fail(true)}
      finally{if(live)timer=setTimeout(poll,15000)}
    }
    timer=setTimeout(poll,15000)
    return ()=>{live=false;clearTimeout(timer)}
  },[])
  const rows=samples.at(-1).rows
  const series=key=>Object.fromEntries(rows.map((r,i)=>[r.name,samples.map(s=>[s.t,s.rows[i]?.[key]??null])]))
  return <>
    {error&&<p role="alert">监控刷新失败，当前为上次读数</p>}
    <div className="model-grid">{rows.map(s=><article key={s.name}>
      <div className="ops-line"><b>{s.name}</b><small role="status" style={{color:s.online?'var(--accent)':'var(--danger)'}}>{s.online?'在线':'监控不可达'}</small></div>
      <p>{s.version||'—'}</p><small>{s.rss_mb??'—'} MiB · {s.mean_ms??'—'} ms（最近 {s.samples||0} 次）</small>
    </article>)}</div>
    <div className="model-grid">{[['mean_ms','平均推理耗时 / ms'],['rss_mb','进程内存 / MiB']].map(([k,title])=><div key={k} style={{minWidth:0}}><h3>{title}</h3>
      {rows.some(r=>r[k]!=null)?<Plot lines={series(k)}/>:<small>暂无采样</small>}</div>)}</div>
  </>
}

export default function ModelCenter({data}){
  const pct=v=>(v*100).toFixed(2)+'%'
  if(!data.services || !data.evaluation)return <p role="alert">模型中心需要新版后端</p>
  return <div className="model-center">
    <h3>服务状态</h3>
    <Live initial={data.services}/>
    {data.history&&<><h3>离线评估 · 2026-12-19</h3>
      <div className="model-grid">{['sentiment','topic'].map(k=>{
        const m=data.history[k]
        return <article key={k}><b>{k==='topic'?'话题分类':'情感分类'} · {m.n} 条</b>
          <p>准确率 {pct(m.accuracy)} · Macro-F1 {m.macro_f1.toFixed(4)}</p>
          <details><summary>分类明细</summary>{Object.entries(m.per_class).map(([label,v])=><p key={label}>{label} · 精确率 {pct(v.precision)} · 召回率 {pct(v.recall)} · F1 {v.f1.toFixed(3)}</p>)}</details></article>})}
        <article><b>语义检索 · {data.history.search.queries} 次查询</b>{Object.entries(data.history.search.metrics).map(([name,v])=><p key={name}>{name} · P@5 {pct(v.p5)} · R@10 {pct(v.recall10)} · NDCG@5 {v.ndcg5.toFixed(4)}</p>)}</article>
      </div></>}
    <h3>离线评估 · 2026-12-20</h3>
    <div className="model-grid">{Object.entries(data.evaluation).map(([k,r])=>{
      const risk=k==='risk', labels=risk?['正常','关注','紧急']:['中性','友善','攻击']
      const {old:a,new:b}=r
      return <article key={k}>
        <b>{risk?'风险分类 · 后端融合':'回复友善度 · 分类头'} · {b.n} 条</b>
        <p>准确率 {pct(a.accuracy)} → <strong>{pct(b.accuracy)}</strong></p>
        <p>Macro-F1 {a.macro_f1.toFixed(4)} → {b.macro_f1.toFixed(4)}</p>
        <p>{labels[2]}识别 {a.matrix[2][2]} → {b.matrix[2][2]} / {b.matrix[2].reduce((x,y)=>x+y)}</p>
        {risk&&<p>正常误判为关注 {a.matrix[0][1]} → {b.matrix[0][1]}</p>}
        <details><summary>新版混淆矩阵</summary>
          <table><thead><tr><th>实际 / 预测</th>{labels.map(l=><th key={l}>{l}</th>)}</tr></thead>
            <tbody>{b.matrix.map((row,i)=><tr key={i}><th>{labels[i]}</th>{row.map((n,j)=><td key={j}>{n}</td>)}</tr>)}</tbody></table>
        </details>
      </article>
    })}</div>
    {data.history&&<Audit history={data.history}/>}
  </div>
}
