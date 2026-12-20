import './model-center.css'

export default function ModelCenter({data}){
  const pct=v=>(v*100).toFixed(2)+'%'
  if(!data.services || !data.evaluation)return <p role="alert">模型中心需要新版后端</p>
  return <div className="model-center">
    <h3>服务状态</h3>
    <div className="model-grid">{data.services.map(s=><article key={s.name}>
      <div className="ops-line"><b>{s.name}</b><small>{s.online?'在线':'未连接监控'}</small></div>
      <p>{s.version || '—'}</p>
      <small>进程内存 {s.rss_mb==null?'—':s.rss_mb+' MiB'} · 平均耗时 {s.mean_ms==null?'—':s.mean_ms+' ms'}（最近 {s.samples||0} 次）</small>
    </article>)}</div>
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
  </div>
}
