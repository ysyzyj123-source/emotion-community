import {useState} from 'react'
import request from '../api/request'
import {Link} from 'react-router-dom'
import './mutual-support.css'

export const intents = {vent:'只想倾诉',comfort:'想被安慰',advice:'寻求建议',resonance:'寻找共鸣',joy:'分享喜悦',experience:'分享经验'}
export const statuses = {waiting:'等待回应',supporting:'互助中',needs_more:'仍需帮助',helped:'已获帮助',closed:'已告一段落'}
export const moods = {much_better:'好多了',better:'好了一些',same:'没有变化',worse:'更难受了',need_help:'还需要帮助'}

export function Checkin({post,onSaved}){
  const [mood,setMood]=useState(post.checkin?.mood==='skip'?'':post.checkin?.mood||'')
  const [helpful,setHelpful]=useState(post.checkin?.helpful??null)
  const [open,setOpen]=useState(Boolean(post.checkin?.due&&!post.checkin?.mood))
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  async function save(skip=false){
    setBusy(true);setError('')
    try{await request.put(`/post/${post.post_id}/checkin`,{mood:skip?'skip':mood,helpful:skip?null:helpful});setOpen(false);await onSaved()}catch(e){setError(e.response?.data?.msg||'保存失败，请重试')}finally{setBusy(false)}
  }
  return <section className="mutual-card" id="checkin"><div className="mutual-heading"><h3>情绪回访</h3>{!open&&<button onClick={()=>setOpen(true)}> {post.checkin?.mood&&post.checkin.mood!=='skip'?'更新反馈':'填写反馈'}</button>}</div>
    {!open&&post.checkin?.mood&&moods[post.checkin.mood]&&<p>你的感受：{moods[post.checkin.mood]}</p>}
    {open&&<><p>现在感觉怎么样了？</p><div className="mutual-options">{Object.entries(moods).map(([key,label])=><button key={key} type="button" aria-pressed={key===mood} onClick={()=>setMood(key)}>{label}</button>)}</div>
      <p>这次社区互动是否帮助到了你？</p><div className="mutual-options">{[[true,'有帮助'],[false,'暂时没有'],[null,'暂不评价']].map(([value,label])=><button key={label} type="button" aria-pressed={helpful===value} onClick={()=>setHelpful(value)}>{label}</button>)}</div>
      <small>感受仅本人可查看。选择仍需帮助会更新公开求助状态，互助效果用于汇总统计。</small><div className="mutual-options"><button type="button" disabled={busy} onClick={()=>save(true)}>跳过</button><button type="button" disabled={!mood||busy} onClick={()=>save()}>保存反馈</button></div></>}
    {error&&<p role="alert">{error}</p>}
  </section>
}

export function RelatedLink({postId}){return <Link to={`/resonance?post=${postId}`}>寻找相似经历 →</Link>}
