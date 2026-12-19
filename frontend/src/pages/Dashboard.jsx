import { useEffect, useRef, useState } from 'react'
import * as echarts from 'echarts'
import { getSentimentTrend, getTopicDistribution, getPostStats } from '../api/dashboard'
import request from '../api/request'
import './dashboard.css'

function Chart({kind,data,error}){
  const ref=useRef(null)
  const valid=kind==='trend'?data?.points?.length:data?.values?.some(n=>n>0)
  useEffect(()=>{
    if(!valid||!ref.current)return
    const el=ref.current
    const chart=echarts.init(el)
    const draw=()=>{
      const css=getComputedStyle(document.documentElement)
      const ink=css.getPropertyValue('--ink').trim()||'#203c36'
      const muted=css.getPropertyValue('--muted').trim()||'#5e766b'
      const accent=css.getPropertyValue('--accent').trim()||'#075e59'
      const border=css.getPropertyValue('--border').trim()||'#dce8e2'
      if(kind==='trend'){
        chart.setOption({
          textStyle:{color:ink,fontFamily:'Microsoft YaHei, sans-serif'},
          grid:{left:45,right:25,top:20,bottom:35,containLabel:true},
          tooltip:{trigger:'axis',formatter:params=>{
            const p=data.points[params[0].dataIndex]
            return '时间：'+(p.time||'未知')+'<br/>情感分值：'+p.valence
          }},
          xAxis:{type:'category',data:data.points.map(p=>p.time||''),axisLabel:{color:muted,formatter:v=>v.slice(5,10)+'\n'+v.slice(11,16),hideOverlap:true},axisLine:{lineStyle:{color:border}}},
          yAxis:{type:'value',min:data.min,max:data.max,axisLabel:{color:muted},splitLine:{lineStyle:{color:border}}},
          series:[{name:'情感分值',type:'line',data:data.points.map(p=>p.valence),smooth:true,symbol:'circle',symbolSize:5,
            lineStyle:{color:accent,width:2},itemStyle:{color:accent},
            markLine:{silent:true,symbol:'none',data:[
              {yAxis:0,lineStyle:{color:muted,type:'dashed'},label:{show:false}},
              {yAxis:data.avg,lineStyle:{color:'#c8994e',type:'solid'},label:{color:ink,formatter:'平均 '+data.avg,position:'insideEndBottom'}}
            ]}}]
        },true)
      }else{
        chart.setOption({
          textStyle:{color:ink,fontFamily:'Microsoft YaHei, sans-serif'},
          color:['#398b73','#88bda6','#cf9d62','#7c9caa','#9bad71','#c891a0','#6c9bbf','#a996c2','#d2bd80','#80bebe','#c9a489','#7eaa8f'],
          tooltip:{trigger:'item',formatter:'{b}<br/>{c} 帖（{d}%）'},
          legend:{type:'scroll',bottom:5,textStyle:{color:muted}},
          series:[{type:'pie',radius:['37%','60%'],center:['50%','45%'],data:data.labels.map((name,i)=>({name,value:data.values[i]})),label:{color:ink},labelLayout:{hideOverlap:true}}]
        },true)
      }
    }
    draw()
    const resize=()=>chart.resize()
    const observer=typeof ResizeObserver==='function'?new ResizeObserver(resize):null
    observer?.observe(el)
    window.addEventListener('resize',resize)
    const themeObserver=new MutationObserver(draw)
    themeObserver.observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']})
    return ()=>{observer?.disconnect();themeObserver.disconnect();window.removeEventListener('resize',resize);chart.dispose()}
  },[kind,data,valid])
  const title=kind==='trend'?'情感趋势':'话题分布'
  return <section className="dash-card">
    <div className="dash-card-heading"><h3>{title}</h3>{kind==='trend'&&<small>最近 50 帖 · −10 至 +10</small>}</div>
    {valid?<div className="dash-chart" ref={ref} role="img" aria-label={title}/>:<div className="dash-chart-empty" role={error?'alert':undefined}>{error?'加载失败，请刷新':data?'暂无统计数据':'加载中…'}</div>}
  </section>
}
const supportRows=[
  ['求助帖回应率','seeking_replied','seeking_posts'],
  ['求助帖24小时回应率','seeking_prompt','seeking_mature'],
  ['发帖人确认有效互助','helped','assessed'],
  ['情绪回访好转比例','improved','feedback_count'],
  ['24 小时内收到首次他人回应','first_reply_within_day','mature_posts'],
  ['回访或更新过的发帖人','returning_authors','authors'],
  ['收到回应后继续留言或更新的帖子','continued_posts','replied_posts']
]

export default function Dashboard({embedded=false,revision=0,adminStats=null,onNavigate}){
  const [stats,setStats]=useState(null)
  const [engagement,setEngagement]=useState(null)
  const [trend,setTrend]=useState(null)
  const [topics,setTopics]=useState(null)
  const [errors,setErrors]=useState({})
  const [sample,setSample]=useState('all')
  useEffect(()=>{
    let active=true
    setErrors({})
    const load=(name,call,setter)=>call().then(res=>{if(active)setter(res.data)}).catch(()=>{if(active)setErrors(old=>({...old,[name]:true}))})
    setStats(null);setEngagement(null);setTrend(null);setTopics(null)
    load('stats',()=>getPostStats(sample),setStats)
    load('engagement',()=>request.get('/dashboard/support-stats',{params:{sample}}),setEngagement)
    load('trend',()=>getSentimentTrend(sample),setTrend)
    load('topics',()=>getTopicDistribution(sample),setTopics)
    return ()=>{active=false}
  },[revision,sample])
  const metrics=[
    {label:'公开帖子',value:stats?.posts,to:'posts',status:'1'},
    {label:'评论与回复',value:stats?.replies},
    {label:'学生总数',value:stats?.users,to:'users'},
    ...(adminStats?[
      {label:'正常学生账号',value:adminStats.users?.active,to:'users',status:'1'},
      {label:'已下架帖子',value:adminStats.posts?.hidden,to:'posts',status:'0'},
      {label:'待处理举报',value:adminStats.reports_pending,to:'reports',status:'0'}
    ]:[])
  ]
  return <div className={'staff-dashboard dash-layout'+(embedded?' dash-embedded':'')}>
    {!embedded&&<h2>数据看板</h2>}
    <div className="dash-card-heading"><select aria-label="互助统计数据范围" value={sample} onChange={e=>setSample(e.target.value)}><option value="all">全部</option><option value="real">非演示数据</option><option value="demo">演示数据</option></select><small>学生账号、下架、举报为全站总数</small></div>
    {errors.stats&&<p role="alert" className="dash-error">概览数据加载失败，请刷新。</p>}
    <div className={'dash-metrics'+(adminStats?' dash-metrics-admin':'')}>
      {metrics.map(({label,value,to,status})=>{
        const contents=<><span>{label}</span><b>{value??'—'}</b></>
        return onNavigate&&to?<button key={label} type="button" className="dash-metric" onClick={()=>onNavigate(to,status)}>{contents}</button>:<div key={label} className="dash-metric">{contents}</div>
      })}
    </div>
    <section className="dash-card dash-engagement" aria-label="近七天互助情况">
      <div className="dash-card-heading"><h3>近七天互助情况</h3></div>
      {errors.engagement&&<p role="alert" className="dash-error">互助统计加载失败，请刷新。</p>}
      {!engagement&&!errors.engagement&&<p className="dash-muted">加载中…</p>}
      {engagement&&<>
        <div className="dash-support-grid">{supportRows.filter(([,a,b])=>a in engagement&&b in engagement).map(([label,a,b])=>{
          const numerator=engagement[a]??0, denominator=engagement[b]??0
          const percentage=denominator>0?numerator/denominator*100:0
          return <div className="dash-support" key={a}><span>{label}</span><div><b>{numerator}</b><small> / {denominator}</small>{denominator>0&&<em>{percentage.toFixed(1)}%</em>}</div><div className="dash-progress"><i style={{width:Math.min(100,percentage)+'%'}}/></div></div>
        })}</div>
        {'waiting' in engagement&&<div className="mutual-options"><span>等待回应 {engagement.waiting} 帖</span><span>平均首次回应 {engagement.average_response_hours==null?'暂无':engagement.average_response_hours+' 小时'}</span></div>}
        {engagement.sentiment_distribution&&<div className="mutual-options">{Object.entries(engagement.sentiment_distribution).map(([label,count])=><span key={label}>{label} {count} 帖</span>)}</div>}
        <small className="dash-muted">统计近七天公开帖子。24 小时回应率仅计算已满 24 小时的帖子；互助效果与情绪改善比例依据学生主动反馈。</small>
      </>}
    </section>
    <div className="dash-charts"><Chart kind="trend" data={trend} error={errors.trend}/><Chart kind="topics" data={topics} error={errors.topics}/></div>
  </div>
}
