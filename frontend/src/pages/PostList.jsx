import {warmModels} from '../api/post'
import {sharePost} from '../phone'
import {Icon} from '../Brand'
import {useEffect,useState,useRef} from 'react'
import {Link,useSearchParams,useLocation} from 'react-router-dom'
import {listPosts,listCategories,searchPosts} from '../api/post'
import {collectPost} from '../api/user'
import {getAuth} from '../store/auth'
import {MediaDisplay} from '../components/CommunityMedia'
import {intents,statuses} from '../components/MutualSupport'
import {visiblePostTags} from './postTags'

export function Portrait({name}) {
  const key=Array.from(name||'').reduce((n,c)=>n+c.codePointAt(0),0)
  return <span className={'portrait tint'+key%5} aria-hidden="true">{Array.from(name||'同')[0]}</span>
}
function Save({post}) {
  const [saved,setSaved]=useState(post.collected)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState(false)
  async function toggle() {
    setBusy(true);setError(false)
    try {const r=await collectPost(post.post_id,!saved);setSaved(r.data.collected)}
    catch {setError(true)} finally {setBusy(false)}
  }
  return <button className="save" disabled={busy} aria-pressed={saved} onClick={toggle}>
    <svg width="17" height="17" viewBox="0 0 20 20" fill={saved?'currentColor':'none'} stroke="currentColor" strokeWidth="1.6"><path d="M5 2h10v15l-5-3-5 3Z"/></svg>
    {error?'重试':busy?'保存中':saved?'已收藏':'收藏'}</button>
}

function Highlight({value,q}){
  if(!q||!value)return value
  return value.split(q).map((part,i)=><span key={i}>{i>0&&<mark>{q}</mark>}{part}</span>)
}
export default function PostList(){
  const historyKey='recent-search-'+getAuth()?.userId
  const [recent,setRecent]=useState(()=>{try{const a=JSON.parse(sessionStorage.getItem(historyKey));return Array.isArray(a)?a.filter(x=>typeof x==='string'):[]}catch{return []}})
  function remember(items){setRecent(items);try{sessionStorage.setItem(historyKey,JSON.stringify(items))}catch{}}
  const [params,setParams]=useSearchParams()
  const location=useLocation()
  const query=params.get('q')||''
  const filter=params.get('support')||''
  const category=Number(params.get('category'))||0
  const page=Math.max(1,Number.parseInt(params.get('page'))||1)
  const [draft,setDraft]=useState(query)
  const [cats,setCats]=useState([])
  const [data,setData]=useState(null)
  const [failed,setFailed]=useState(false)
  const [retry,setRetry]=useState(0)
  const [catError,setCatError]=useState(false)
  const [phone,setPhone]=useState(()=>matchMedia('(max-width:760px)').matches)
  const [more,setMore]=useState(''),[pull,setPull]=useState(0),[menu,showMenu]=useState(null)
  const cursor=useRef(page),edge=useRef(),gesture=useRef(),hold=useRef(),restore=useRef(null)
  useEffect(()=>{
    const mq=matchMedia('(max-width:760px)')
    const sync=()=>setPhone(mq.matches)
    mq.addEventListener('change',sync)
    return ()=>{mq.removeEventListener('change',sync);clearTimeout(hold.current)}
  },[])
  const input=useRef()
  const student=getAuth()?.role==='student'
  const hour=new Date().getHours()
  function change(values){
    const next=new URLSearchParams(params)
    for(const [k,v] of Object.entries({page:null,...values})) v?next.set(k,v):next.delete(k)
    setParams(next)
    window.scrollTo(0,0)
  }
  useEffect(()=>setDraft(query),[query])
  useEffect(()=>{
    let live=true
    setCatError(false)
    listCategories().then(r=>{if(live)setCats(r.data)}).catch(()=>{if(live)setCatError(true)})
    return ()=>{live=false}
  },[retry])
  useEffect(()=>{
    let live=true
    cursor.current=page;setMore('')
    restore.current=location.state?.anchor||sessionStorage.getItem('feed-pos-'+location.key)
    setData(null);setFailed(false)
    const options={page,support:filter||undefined,category_id:category||undefined}
    const task=query?searchPosts({...options,q:query,page_size:20}):listPosts({...options,per_page:20})
    task.then(r=>{if(live)setData(r.data)}).catch(()=>{if(live)setFailed(true)})
    return ()=>{live=false}
  },[query,page,filter,category,retry,phone,location.key])
  useEffect(()=>{
    if(!data)return
    const target=document.getElementById('entry-'+restore.current)
    if(!target)return
    const id=requestAnimationFrame(()=>{target.scrollIntoView({block:'center'});restore.current=null})
    return ()=>cancelAnimationFrame(id)
  },[data,location.key])
  useEffect(()=>{
    const handler=e=>{
      if(e.key==='/' && !e.ctrlKey && !e.metaKey && !e.altKey && !e.target.closest('input,textarea,select,[contenteditable]')){
        e.preventDefault();input.current?.focus()
      }
    }
    window.addEventListener('keydown',handler)
    return ()=>window.removeEventListener('keydown',handler)
  },[])
  useEffect(()=>{
    if(!phone||!data||cursor.current>=data.pages||more==='failed')return
    let live=true,loading=false
    const next=async()=>{
      if(loading||!live)return
      loading=true;setMore('loading')
      const n=cursor.current+1
      const opts={page:n,support:filter||undefined,category_id:category||undefined}
      try{
        const r=await (query?searchPosts({...opts,q:query,page_size:20}):listPosts({...opts,per_page:20}))
        if(!live)return
        const seen=new Set(data.items.map(p=>p.post_id))
        const items=r.data.items.filter(p=>!seen.has(p.post_id))
        cursor.current=n
        setData({...r.data,items:[...data.items,...items]});setMore('')
      }catch{if(live)setMore('failed')}
    }
    const observer=new IntersectionObserver(entries=>{if(entries[0]?.isIntersecting)next()},{rootMargin:'300px'})
    if(edge.current)observer.observe(edge.current)
    if(restore.current&&!document.getElementById('entry-'+restore.current)&&cursor.current<Number(sessionStorage.getItem('feed-page-'+restore.current)))next()
    return ()=>{live=false;observer.disconnect()}
  },[phone,data,more==='failed',query,filter,category,page,retry])
  const reset=()=>{setDraft('');setParams({})}
  const source=location.pathname+location.search
  return <div className="hub" onTouchStart={e=>{
    gesture.current=phone&&!scrollY&&e.touches.length===1?e.touches[0].clientY:null
  }} onTouchMove={e=>{
    clearTimeout(hold.current)
    if(gesture.current!=null)setPull(Math.min(75,Math.max(0,(e.touches[0].clientY-gesture.current)/2)))
  }} onTouchCancel={()=>{clearTimeout(hold.current);setPull(0)}} onTouchEnd={()=>{
    clearTimeout(hold.current);if(pull>=50)setRetry(v=>v+1);setPull(0)
  }}>
    {pull>0&&<div style={{height:pull,textAlign:'center'}}>{pull>=50?'松开刷新':'下拉刷新'}</div>}
    {menu&&<dialog ref={el=>{if(el&&!el.open)el.showModal()}} onClose={()=>showMenu(null)}>
      <h3>{menu.title}</h3><Link to={'/post/'+menu.post_id}>查看帖子</Link>
      <button onClick={()=>sharePost(menu.post_id).then(()=>showMenu(null)).catch(()=>showMenu(null))}>分享链接</button>
      {student&&<Save post={menu}/>}<button onClick={()=>showMenu(null)}>取消</button>
    </dialog>}
    <header className="hub-head">
      <h1>互助社区</h1>
      <form role="search" onSubmit={e=>{e.preventDefault();const term=draft.trim();if(term)remember([term,...recent.filter(x=>x!==term)].slice(0,6));change({q:term})}}>
        <datalist id="recent-terms">{recent.map(t=><option key={t} value={t}/>)}</datalist>
        {recent.length>0&&!draft&&<button type="button" onClick={()=>remember([])}>清空历史</button>}
        <input list="recent-terms" ref={input} type="search" onFocus={()=>warmModels('search')} value={draft} onChange={e=>setDraft(e.target.value)} maxLength={100} placeholder="搜索话题、帖子或感受" aria-label="搜索帖子"/>
        {query&&<button type="button" onClick={()=>{setDraft('');change({q:null})}}>清除</button>}
        <button type="submit">搜索</button>
      </form>
    </header>
    <div className="hub-grid">
      <section className="river">
        {student&&!query&&!category&&!filter&&page===1&&<div className="lake"><h2>{hour<6?'夜深了':hour<12?'早上好':hour<18?'下午好':'晚上好'}，今天过得怎么样？</h2><div className="lake-actions"><Link to="/post/new" state={{source}}>＋ 分享心情</Link><Link className="lake-wellbeing" to="/wellbeing"><span className="lake-leaf"><Icon to="/wellbeing"/></span><span>心灵空间</span><span aria-hidden="true" className="lake-chevron">›</span></Link></div></div>}
        <nav className="feed-tabs" aria-label="回应状态">
          {[['','最新分享'],['waiting','等待回应'],['seeking','征求建议']].map(([key,label])=>
          <button key={key} aria-pressed={key===filter} onClick={()=>change({support:key})}>{label}</button>)}
          {student&&<Link to="/post/new" state={{source}}>写帖子</Link>}
        </nav>
        <select aria-label="筛选板块" className="mobile-cats" value={category} onChange={e=>change({category:Number(e.target.value)})}>
          <option value={0}>全部板块</option>{cats.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        {(query||category>0||filter)&&<div className="results"><span>{query&&'“'+query+'” '}{cats.find(c=>c.id===category)?.name} {data&&'共 '+data.total+' 篇'} {data?.mode==='keyword'?' · 关键词匹配':data?.mode?' · 智能搜索前 100 条':''}</span><button onClick={reset}>重置筛选</button></div>}
        {failed?<div className="blank" role="alert">帖子加载失败 <button onClick={()=>setRetry(n=>n+1)}>重新加载</button></div>:!data?<div role="status" className="loading-lines" aria-label="正在加载帖子"><i/><i/><i/></div>:!data.items.length?<div className="blank"><h3>这里暂时没有帖子</h3><button onClick={reset}>浏览全部分享</button></div>:data.items.map(p=>{
          const to='/post/'+p.post_id
          const categoryName=cats.find(c=>c.id===p.category_id)?.name||p.category
          return <article className="entry" id={"entry-"+p.post_id} key={p.post_id}
            onClickCapture={e=>{if(e.target.closest('a')){sessionStorage.setItem('feed-pos-'+location.key,p.post_id);sessionStorage.setItem('feed-page-'+p.post_id,cursor.current)}}}
            onTouchStart={e=>{if(phone&&!e.target.closest('button,img,audio'))hold.current=setTimeout(()=>showMenu(p),550)}}
            onContextMenu={e=>{if(phone)e.preventDefault()}}>
            <header><Portrait name={p.author_nickname}/><div><strong>{p.author_nickname}</strong><time>{p.create_time}</time></div>
              {categoryName&&<button className="chip" onClick={()=>change({category:p.category_id})}>{categoryName}</button>}</header>
            <Link className="read" to={to} state={{source,anchor:p.post_id}}>
              <h2><Highlight value={p.title} q={query}/></h2>{p.content&&<p><Highlight value={p.content} q={query}/>{p.truncated?'…':''}</p>}
            </Link>
            <MediaDisplay media={p.media}/>
            {(visiblePostTags(p.tags)||p.seeking_support||p.support_intent||p.support_status)&&<div className="tags">{p.support_intent&&<span className="mutual-badge">{intents[p.support_intent]}</span>}{p.support_status?<b>{statuses[p.support_status]}</b>:p.seeking_support&&<b>想听听建议</b>} {visiblePostTags(p.tags)}</div>}
            {!student&&<small>情感 {p.sentiment} · {p.emergency} · 情感值 {p.emotion_value}</small>}
            <footer><Link to={to+'#responses'} state={{source,anchor:p.post_id}}>{p.responses?p.responses+' 条他人回应':'成为第一个回应的人'}　→</Link>
              {student&&<Save post={p}/>}</footer>
          </article>
        })}
        {phone&&data&&cursor.current<data.pages&&<div ref={edge} className="phone-more" role="status">{more==='failed'?<button onClick={()=>setMore('')}>重试加载</button>:'加载中…'}</div>}
        {(!phone||page>1)&&data?.pages>1&&<nav className="pages"><button disabled={page<=1} onClick={()=>change({page:page-1})}>上一页</button>{page} / {data.pages}<button disabled={page>=data.pages} onClick={()=>change({page:page+1})}>下一页</button></nav>}
      </section>
      <aside className="rail">
        <section className="channels"><h3>浏览板块</h3>
          {[{id:0,name:'全部板块'},...cats].map(c=><button key={c.id} aria-pressed={category===c.id} onClick={()=>change({category:c.id})}>{c.name}</button>)}
          {catError&&<button onClick={()=>setRetry(n=>n+1)}>重试加载板块</button>}
        </section>
        {student&&<section><h3>我的空间</h3><Link to="/profile?tab=collections">收藏的帖子</Link><Link to="/profile?tab=following">关注的进展</Link><Link to="/wellbeing?tab=diary">写私人日记</Link><Link to="/support">联系老师</Link></section>}
      </aside>
    </div>
  </div>
}
