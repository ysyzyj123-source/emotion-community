import {useEffect,useState} from 'react'
import {Link,useSearchParams} from 'react-router-dom'
import request from '../api/request'
import {listPosts} from '../api/post'
import {intents,statuses} from '../components/MutualSupport'

export default function Resonance(){
  const [params,setParams]=useSearchParams()
  const mode=params.get('mode')||'similar', q=params.get('q')||'', post=params.get('post')||''
  const [draft,setDraft]=useState(q),[data,setData]=useState(null),[error,setError]=useState(''),[retry,setRetry]=useState(0)
  useEffect(()=>{setDraft(q)},[q])
  useEffect(()=>{let active=true;setData(null);setError('');
    const load=mode!=='similar'?listPosts({support:mode,per_page:20}):(q||post)?request.get('/search/resonance',{params:{q:q||undefined,post_id:post||undefined},timeout:35000}):null
    if(load)load.then(r=>{if(active)setData(r.data)}).catch(e=>{if(active)setError(e.response?.data?.msg||'加载失败')});return()=>{active=false}
  },[mode,q,post,retry])
  return <section className="resonance-page"><h1>寻找共鸣</h1><nav className="mutual-options" aria-label="共鸣栏目">{[['similar','相似经历'],['waiting','等待回应'],['recovery','走出低谷']].map(([key,label])=><button key={key} aria-pressed={mode===key} onClick={()=>setParams(key==='similar'?{}:{mode:key})}>{label}</button>)}</nav>
  {mode==='similar'&&<form className="resonance-search" onSubmit={e=>{e.preventDefault();if(draft.trim())setParams({q:draft.trim()})}}><input aria-label="寻找相似经历" placeholder="输入你正在经历的事情" maxLength={100} value={draft} onChange={e=>setDraft(e.target.value)}/><button type="submit" disabled={!draft.trim()}>寻找</button></form>}
  {error?<p role="alert">{error} <button onClick={()=>setRetry(n=>n+1)}>重试</button></p>:!data?(mode!=='similar'||q||post?<p>加载中…</p>:<div className="mutual-card"><Link to="/?support=waiting">看看还在等待回应的同学 →</Link></div>):!data.items?.length?<p>暂时没有匹配的经历。</p>:<><div>{data.mode==='keyword'?'关键词匹配':data.mode==='category'?'同板块经历':null}</div>{data.items.map(p=><article className="mutual-card resonance-result" key={p.post_id}><small>{p.author_nickname} {p.category&&' · '+p.category}</small><Link to={`/post/${p.post_id}`} state={{source:'/resonance?'+params.toString()}}><h3>{p.title}</h3><p>{p.content}</p></Link>{p.support_intent&&<span className="mutual-badge">{intents[p.support_intent]}</span>}{p.support_status&&<span className="mutual-badge">{statuses[p.support_status]}</span>}</article>)}</>}
  </section>
}
