import {useState} from 'react'
import request from '../api/request'
import {Link} from 'react-router-dom'
import './mutual-support.css'

export const intents = {vent:'只想倾诉',comfort:'想被安慰',advice:'寻求建议',resonance:'寻找共鸣',joy:'分享喜悦',experience:'分享经验'}
export const statuses = {waiting:'等待回应',supporting:'互助中',needs_more:'仍需帮助',helped:'已获帮助',closed:'已告一段落'}
export const moods = {much_better:'好多了',better:'好了一些',same:'没有变化',worse:'更难受了',need_help:'还需要帮助'}

export function Checkin({post,onSaved}){
  const [mood,setMood]=useState('')
  const [needs,setNeeds]=useState(false)
  const [evaluate,setEvaluate]=useState(false)
  async function toggleReminders(){
    setBusy(true)
    try{await request.put('/post/'+post.post_id+'/evolution/reminders',{muted:!post.checkin.muted});await onSaved()}
    catch{setError('未能保存提醒设置')}finally{setBusy(false)}
  }
  const [helpful,setHelpful]=useState(null)
  const [open,setOpen]=useState(Boolean(post.checkin?.due))
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  async function save(skip=false){
    setBusy(true);setError('')
    try{await request.put(`/post/${post.post_id}/checkin`,{stage:post.checkin.stage,needs_help:!skip&&needs,evaluate:!skip&&evaluate,mood:skip?'skip':mood,helpful:skip?null:helpful});setOpen(false);await onSaved()}catch(e){setError(e.response?.data?.msg||'保存失败，请重试')}finally{setBusy(false)}
  }
  return <section className="mutual-card" id="checkin"><div className="mutual-heading"><h3>情绪回访{post.checkin.stage?' · '+(post.checkin.stage===168?'7天':post.checkin.stage+'小时'):''}</h3><button disabled={busy} onClick={toggleReminders}>{post.checkin.muted?'恢复提醒':'关闭提醒'}</button>{!open&&<button onClick={()=>setOpen(true)}> {post.checkin?.mood&&post.checkin.mood!=='skip'?'更新反馈':'填写反馈'}</button>}</div>
    {!open&&post.checkin?.mood&&moods[post.checkin.mood]&&<p>你的感受：{moods[post.checkin.mood]}</p>}
    {open&&<><p>和发帖时相比，现在感觉怎么样？</p><div className="mutual-options">{Object.entries(moods).filter(([k])=>k!=='need_help').map(([key,label])=><button key={key} type="button" aria-pressed={key===mood} onClick={()=>setMood(key)}>{label}</button>)}</div>
      <p>这次社区互动是否帮助到了你？</p><div className="mutual-options">{[[true,'有帮助'],[false,'暂时没有'],[null,'暂不评价']].map(([value,label])=><button key={label} type="button" aria-pressed={helpful===value} onClick={()=>setHelpful(value)}>{label}</button>)}</div>
      <label className="evo-option"><input type="checkbox" checked={needs} onChange={e=>setNeeds(e.target.checked)}/>我仍需支持（更新公开求助状态）</label>
      {post.checkin.stage>0&&<label className="evo-option"><input type="checkbox" checked={evaluate} onChange={e=>setEvaluate(e.target.checked)}/>同意本阶段首次回访用于算法对照统计</label>}
      <small>回访默认仅自己可见，可在表达轨迹中单独分享。互助效果用于汇总统计。</small><div className="mutual-options"><button type="button" disabled={busy} onClick={()=>save(true)}>跳过</button><button type="button" disabled={!mood||busy} onClick={()=>save()}>保存反馈</button></div></>}
    {error&&<p role="alert">{error}</p>}
  </section>
}

export function RelatedLink({postId}){return <Link to={`/resonance?post=${postId}`}>寻找相似经历 →</Link>}
