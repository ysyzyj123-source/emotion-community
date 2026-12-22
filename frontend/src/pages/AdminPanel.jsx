import {ScorePanel,GrantPanel} from './ReviewTools'
import Badge from '../Badge'
import {useEffect,useRef,useState} from 'react'
import request from '../api/request'
import {MediaDisplay} from '../components/CommunityMedia'
import Avatar from '../components/Avatar'
import {groupDiscussion} from './adminDiscussion'
import Dashboard from './Dashboard'
import {Evaluation} from '../components/Evolution'
import './management.css'
import ModelCenter from './ModelCenter'
import TeacherReview from './TeacherReview'
import AppUpdatePanel from './AppUpdatePanel'

const tabs={home:'数据看板',reports:'举报处理',users:'学生账号','teacher-applications':'教师认证',posts:'内容管理',replies:'评论审核',categories:'社区板块',points:'积分规则',models:'模型中心','app-update':'应用更新',logs:'操作日志'}
const contentTabs={posts:'帖子',replies:'评论'}
const isContent=k=>k==='posts'||k==='replies'
const urls={users:'users',posts:'posts/audit',points:'config/points','stats/board':'stats/board','app-update':'app-releases'}
const states={reports:['待处理','已结案'],users:['已停用','正常'],posts:['已下架','已发布'],replies:['已隐藏','可见'],categories:['已停用','已启用']}
const verbs={users:['停用','启用'],posts:['下架','恢复'],replies:['隐藏','恢复'],categories:['停用','启用']}
const hints={users:'昵称',posts:'标题、正文或评论',replies:'评论内容',reports:'举报原因',categories:'板块名称',logs:'操作原文或编号'}
const actions={post:'发布帖子',reply:'有效回复',warm_reply:'温暖回应',adopted:'回复被采纳',reply_liked:'回复获赞',post_replied:'帖子收到回复',triple_hug:'收到三连关怀'}
function translate(s=''){
  const match=s.match(/^(user|posts?|replies|categories) (\d+) status=([01])$/)
  if(match){
    const k=({user:'users',post:'posts'})[match[1]]||match[1]
    return verbs[k][match[3]]+({users:'学生账号',posts:'帖子',replies:'评论',categories:'板块'})[k]+' #'+match[2]
  }
  return s.replace(/^points (\w+)=(\d+)$/,(_,a,n)=>(actions[a]||a)+'奖励调整为 '+n+' 分')
    .replace(/^report (\d+) hide$/,'举报 #$1 · 隐藏并结案').replace(/^report (\d+) dismiss$/,'举报 #$1 · 已驳回')
    .replace(/^category (\d+) sort=(\d+)$/,'板块 #$1 · 排序调整为 $2')
}
function title(k,r){
  if(k==='logs')return translate(r.content)
  if(k==='reports')return r.title.replace(/^post /,'帖子 ').replace(/^reply /,'评论 ')
  if(k==='replies')return r.author||'评论'
  return r.nickname||r.title||r.label||'未命名'
}
function meta(k,r){
  return ({users:[(r.points??0)+' 积分'],posts:[r.author,r.category,r.sentiment,r.emergency],replies:[r.author,r.tone==='攻击'?'疑似攻击':r.tone,
    ['攻击','中性','友善'].includes(r.tone)&&r.aggression!=null&&r.sunshine!=null&&
      '攻击值 '+r.aggression.toFixed(2)+' / 阳光值 '+r.sunshine.toFixed(2),r.post_title&&'帖子：'+r.post_title],
    logs:[r.title],reports:[r.resolution==='hide'?'已隐藏':r.resolution==='dismiss'?'已驳回':''],
    categories:['排序 '+r.sort],points:[r.points+' 分']})[k]||[]
}
const get=(k,params)=>request.get('/admin/'+(urls[k]||'manage/'+k),{params}).then(r=>r.data)
function Modal({close,children,wide=false}){
  const ref=useRef()
  useEffect(()=>{const el=ref.current;el.showModal();return ()=>el.close()},[])
  return <dialog className={'ops-dialog'+(wide?' ops-post-dialog':'')} ref={ref} aria-labelledby="ops-title" onCancel={e=>{e.preventDefault();close()}} onClick={e=>{if(e.target===ref.current)close()}}><div>{children}</div></dialog>
}
function ReviewComment({reply,mediaBase,working,onModerate,nested=false}){
  const name=reply.author_nickname||'未知用户'
  return <div className={'ops-discussion-comment'+(nested?' nested':'')}>
    <div className="reply-head"><Avatar appearance={reply.appearance}/><strong>{name}</strong>{reply.reply_to_nickname&&<small>回复 {reply.reply_to_nickname}</small>}<time>{reply.create_time}</time>{reply.hidden&&<span className="ops-state s0">已隐藏</span>}</div>
    {reply.content&&<div className="ops-comment-body">{reply.content}</div>}
    <MediaDisplay media={reply.media} mediaBase={mediaBase}/>
    <div className="ops-comment-actions"><span>{reply.pinned?'置顶 · ':''}{reply.adopted?'已采纳 · ':''}{reply.like_count??0} 个赞</span><button disabled={working} onClick={()=>onModerate(reply)}>{reply.hidden?'恢复评论':'隐藏评论'}</button></div>
  </div>
}
function PostDiscussion({post}){
  const [rows,setRows]=useState(null),[error,setError]=useState(''),[actionError,setActionError]=useState('')
  const [attempt,retry]=useState(0),[working,setWorking]=useState(false),[legacy,setLegacy]=useState(false)
  const [shown,setShown]=useState(20)
  const lock=useRef(false),alive=useRef(true)
  useEffect(()=>{alive.current=true;return ()=>{alive.current=false}},[])
  useEffect(()=>{
    const controller=new AbortController(), base='/admin/posts/'+post.id
    let live=true
    setRows(null);setError('');setLegacy(false);setShown(20)
    request.get(base+'/replies',{signal:controller.signal}).then(res=>({items:res.data.items,legacy:false})).catch(async e=>{
      if(e.response?.status!==404||post.status!==1||!live)throw e
      const res=await request.get('/reply/post/'+post.id,{signal:controller.signal})
      return {items:res.data.items.flatMap(r=>[r,...(r.children||[])]).map(r=>({...r,hidden:false})),legacy:true}
    }).then(data=>{if(live){setRows(data.items);setLegacy(data.legacy)}}).catch(e=>{if(live)setError(e.response?.data?.msg||'评论加载失败，请重试')})
    return ()=>{live=false;controller.abort()}
  },[post.id,post.status,attempt])
  async function moderate(reply){
    if(lock.current||!confirm(reply.hidden?'恢复这条评论？':'隐藏这条评论？'))return
    lock.current=true;setWorking(true);setActionError('')
    try{
      await request.put('/admin/manage/replies/'+reply.reply_id,{status:reply.hidden?1:0})
      if(alive.current)setRows(items=>items.map(r=>r.reply_id===reply.reply_id?{...r,hidden:!reply.hidden}:r))
    }catch(e){if(alive.current)setActionError(e.response?.data?.msg||'操作失败，请重试')}
    finally{lock.current=false;if(alive.current)setWorking(false)}
  }
  const base=legacy?'/post/media':'/admin/posts/'+post.id+'/media'
  const groups=rows?groupDiscussion(rows):[]
  return <section className="ops-discussion" aria-label="帖子评论区">
    <div className="ops-discussion-heading"><h3>评论{rows&&<small> {rows.length}</small>}</h3></div>
    {legacy&&<p className="ops-discussion-note">当前仅显示公开评论，重启后端后可查看已隐藏的评论。</p>}
    {actionError&&<p role="alert" className="ops-post-error">{actionError}</p>}
    {error?<div className="ops-post-error" role="alert">{error} <button onClick={()=>retry(n=>n+1)}>重试</button></div>:!rows?<div className="ops-post-loading">正在加载评论…</div>:!rows.length?<p className="ops-discussion-note">暂无评论</p>:groups.slice(0,shown).map(group=><article key={group.reply_id} className="ops-discussion-thread">
      <ReviewComment reply={group} mediaBase={base} working={working} onModerate={moderate}/>
      {group.children.length>0&&<div className="ops-discussion-children">{group.children.map(r=><ReviewComment key={r.reply_id} reply={r} mediaBase={base} working={working} onModerate={moderate} nested/>)}</div>}
    </article>)}
    {shown<groups.length&&<button onClick={()=>setShown(n=>n+20)}>查看更多评论</button>}
  </section>
}
function PostReview({row,onChangeStatus,busy}){
  const [detail,setDetail]=useState(null),[error,setError]=useState(''),[attempt,retry]=useState(0)
  useEffect(()=>{
    const controller=new AbortController()
    let live=true
    setDetail(null);setError('')
    const options={signal:controller.signal}
    const base='/admin/posts/'+row.id
    request.get(base,options).then(res=>({...res.data,mediaBase:base+'/media'})).catch(async e=>{
      // An already-running older server can still provide published post details.
      if(e.response?.status!==404||row.status!==1||!live)throw e
      const res=await request.get('/post/'+row.id,options)
      return {...row,...res.data,author:res.data.author_nickname||row.author,mediaBase:'/post/media'}
    }).then(value=>{if(live)setDetail(value)}).catch(e=>{if(live)setError(e.response?.data?.msg||'详情加载失败，请重试')})
    return ()=>{live=false;controller.abort()}
  },[row.id,row.status,attempt])
  const post=detail||row
  return <section className="ops-post-detail">
    <header><div className="ops-post-byline"><span>{post.author||'未知'}</span><span>{post.create_time}</span><span className={'ops-state s'+post.status}>{states.posts[post.status]}</span></div>
      <h2>{post.title}</h2>
      <div className="ops-post-meta">{[post.category,post.sentiment,post.emergency].filter(Boolean).map((v,i)=><span key={i}>{v}</span>)}</div>
    </header>
    <div className="ops-post-content">{post.content}</div>
    {error?<div className="ops-post-error" role="alert">{error} <button onClick={()=>retry(n=>n+1)}>重试</button></div>:!detail?<div className="ops-post-loading">正在加载帖子附件…</div>:<>
      {detail.tags&&<div className="ops-post-tags">{detail.tags}</div>}
      <MediaDisplay media={detail.media} mediaBase={detail.mediaBase} eager/>
    </>}
    <footer className="ops-line ops-post-actions"><button className="primary" disabled={busy} onClick={()=>onChangeStatus(post,1-post.status)}>{verbs.posts[1-post.status]}帖子</button></footer>
    <ScorePanel id={post.id}/>
    <PostDiscussion key={post.id} post={post}/>
  </section>
}
export default function AdminPanel(){
  const [tab,select]=useState('home'),[page,go]=useState(1),[size,resize]=useState(10)
  const [tone,setTone]=useState('')
  const [keyword,search]=useState(''),[query,apply]=useState(''),[status,filter]=useState('')
  const [data,set]=useState(null),[stats,board]=useState({}),[revision,reload]=useState(0)
  const [error,fail]=useState(''),[picked,pick]=useState([]),[modal,open]=useState(null),[busy,lock]=useState(false)
  const [notice,say]=useState('')
  const [pendingApplications,setPendingApplications]=useState(0)
  useEffect(()=>{let live=true;const load=()=>get('teacher-applications',{status:'pending',page_size:1}).then(r=>{if(live)setPendingApplications(r.pending)}).catch(()=>{});load();const timer=setInterval(load,30000);return ()=>{live=false;clearInterval(timer)}},[revision])
  const refresh=()=>reload(n=>n+1)
  function jump(k,state=''){if(k!==tab)set(null);select(k);setTone('');filter(state);go(1);search('');apply('');pick([]);open(null);say('')}
  useEffect(()=>{if(!notice)return;const t=setTimeout(()=>say(''),3000);return ()=>clearTimeout(t)},[notice])
  useEffect(()=>{
    let live=true
    set(null);fail('');pick([])
    const list=tab==='home'?Promise.all([get('reports',{status:0,page_size:5}),get('logs',{page_size:6})])
      :get(tab,{page,page_size:size,keyword:query,status,tone})
    list.then(d=>{if(live){if(page>1&&!d.items?.length)go(page-1);else set(d)}})
      .catch(e=>{if(live)fail(e.response?.data?.msg||'列表加载失败，请重试')})
    return ()=>{live=false}
  },[tab,page,size,query,status,tone,revision])
  useEffect(()=>{let live=true;get('stats/board').then(s=>{if(live)board(s)}).catch(()=>{if(live)board({failed:true})});return ()=>{live=false}},[revision,tab])
  async function save(body){
    if(busy)return
    const {k,rows}=modal
    lock(true)
    const errors=[]
    for(const r of rows){
      const path=['users','posts'].includes(k)?k+'/'+r.id+'/status':'manage/'+k+'/'+(r.action||r.id)
      try{await request.put('/admin/'+path,body)}
      catch(e){errors.push((k==='users'||isContent(k)?title(k,r):'#'+(r.id||r.label))+' '+(e.response?.data?.msg||'请求失败，请刷新核对'))}
    }
    lock(false);open(null);refresh()
    if(errors.length)open({errors})
    else say('已更新 '+rows.length+' 条记录')
  }
  const rows=data?.rules||data?.items||[]
  const bulk=['users','replies'].includes(tab)
  function toggle(r){pick(ids=>ids.includes(r.id)?ids.filter(id=>id!==r.id):[...ids,r.id])}
  const inspect=(k,r)=>open({k,rows:[r]})
  const ask=(k,rows,state)=>open({k,rows,state})
  const k=modal?.k,original=modal?.rows?.[0],r=k==='replies'?(data?.items?.find(x=>x.id===original?.id)||original):original
  const pages=Math.ceil((data?.total||0)/size)
  return <section className="management ops">
    <div className="ops-line ops-page-heading"><h2>{tabs[tab]}</h2><button onClick={refresh}>刷新</button></div>
    <div className="ops-box">
    <nav aria-label="管理模块">{Object.entries(tabs).map(([key,name])=><button key={key} aria-pressed={tab===key} onClick={()=>jump(key)}>{name}<Badge count={key==='teacher-applications'?pendingApplications:key==='reports'?stats.reports_pending:0}/></button>)}</nav>
    {tab==='home'&&<><Dashboard embedded revision={revision} adminStats={stats} onNavigate={jump}/><Evaluation revision={revision}/>{stats.failed&&<p className="ops-empty" role="alert">管理统计加载失败，请刷新</p>}</>}
    {hints[tab]&&<form className="ops-line ops-tools" onSubmit={e=>{e.preventDefault();apply(keyword.trim());go(1)}}>
      <input type="search" aria-label="关键词" value={keyword} placeholder={'搜索'+hints[tab]} onChange={e=>search(e.target.value)}/>
      {tab==='replies'&&<select aria-label="友善度" value={tone} onChange={e=>{setTone(e.target.value);go(1)}}>
        <option value="">全部语气</option><option value="攻击">疑似攻击</option><option>中性</option><option>友善</option>
      </select>}
      {states[tab]&&<select aria-label="状态" value={status} onChange={e=>{filter(e.target.value);go(1)}}><option value="">全部状态</option>{states[tab].map((s,i)=><option key={s} value={i}>{s}</option>)}</select>}
      <button className="primary">查询</button><button type="button" onClick={()=>jump(tab)}>重置</button>
      {tab==='logs'&&<select aria-label="操作类型" value={['user ','report ','points ','category ','replies ','post '].includes(query)?query:''} onChange={e=>{search(e.target.value);apply(e.target.value);go(1)}}><option value="">全部操作</option>{['user ','report ','points ','category ','replies ','post '].map((v,i)=><option key={v} value={v}>{['账号','举报','积分','板块','评论','帖子'][i]}</option>)}</select>}
    </form>}
    {notice&&<output>{notice}</output>}
    {error?<div className="ops-empty">{error} <button onClick={refresh}>重试</button></div>:!data?<div className="ops-empty">正在加载…</div>:tab==='teacher-applications'?<TeacherReview data={data} refresh={refresh} status={status} filter={filter} page={page} pages={pages} go={go}/>:tab==='models'?<ModelCenter data={data}/>:tab==='app-update'?<AppUpdatePanel data={data} refresh={refresh} say={say}/>:tab==='home'?<div className="ops-home">
      {['reports','logs'].map((key,i)=><section key={key}><div className="ops-line"><h3>{i?'最近操作':'待处理举报'}</h3><button onClick={()=>jump(key,i?'':'0')}>查看全部 →</button></div>
        {!data[i].items.length&&<div className="ops-empty">{i?'暂无操作记录':'当前没有待处理的举报'}</div>}
        {data[i].items.map(item=><button key={item.id} className="ops-event" onClick={()=>inspect(key,item)}><strong>{title(key,item)}</strong><small>{i?item.title+' · '+item.create_time:item.content}</small></button>)}
      </section>)}
    </div>:<>
      <div className="ops-line ops-bar"><span>{bulk&&rows.length>0&&<label><input type="checkbox" checked={picked.length===rows.length} onChange={e=>pick(e.target.checked?rows.map(x=>x.id):[])}/> 本页全选　</label>}{tab==='points'?'每 '+data.level_step+' 分升一级，调整仅影响后续奖励。':'共 '+data.total+' 条'}</span>
      {picked.length>0&&<div>已选 {picked.length} 项 {verbs[tab]?.map((v,i)=>{const targets=rows.filter(x=>picked.includes(x.id)&&x.status!==i);return <button key={i} disabled={!targets.length} onClick={()=>ask(tab,targets,i)}>{v} {targets.length} 项</button>})}</div>}</div>
      {!rows.length&&<div className="ops-empty">没有符合条件的记录</div>}
      {rows.map(item=><div className={'ops-row'+(tab==='users'?' ops-user-row':'')} key={item.id||item.action}>
        {bulk&&<input type="checkbox" aria-label={'选择 '+(tab==='replies'?(item.content||title(tab,item)).slice(0,80):title(tab,item))} checked={picked.includes(item.id)} onChange={()=>toggle(item)}/>}
        {tab==='users'?<button className="ops-event ops-user-summary" onClick={()=>inspect(tab,item)}><strong>{title(tab,item)}</strong><span className="ops-user-points"><b>{item.points??0}</b> 积分</span></button>:<>
        <button className="ops-event" onClick={()=>inspect(tab,item)}><strong>{tab==='replies'?(item.content||'附件评论'):title(tab,item)}</strong>
        {item.content&&tab!=='logs'&&tab!=='replies'&&<span>{item.content}</span>}
        <small>{[!isContent(tab)&&item.id&&'#'+item.id,...meta(tab,item),item.create_time,tab==='posts'&&typeof item.reply_count==='number'?item.reply_count+' 条评论':''].filter(Boolean).join(' · ')}</small></button>
        {tab==='posts'&&(item.image_count>0||item.audio_count>0)&&<span className="ops-attachment-count">{[item.image_count>0&&item.image_count+' 张图片',item.audio_count>0&&item.audio_count+' 条语音'].filter(Boolean).join(' · ')}</span>}
        {states[tab]&&<span className={'ops-state s'+item.status}>{states[tab][item.status]}</span>}
        <button onClick={()=>inspect(tab,item)}>{['points','categories'].includes(tab)?'编辑':tab==='reports'&&!item.status?'处理':tab==='posts'?'审查详情':'详情'}</button>
        </>}
        {verbs[tab]&&<button onClick={()=>ask(tab,[item],1-item.status)}>{verbs[tab][1-item.status]}</button>}
      </div>)}
      {tab==='points'&&<p style={{margin:'12px 2px',color:'var(--muted)',fontSize:13,lineHeight:1.7}}>可增加积分的方式：以上全部自动规则（发布帖子、回复、温暖回应、帖子收到回复、回复被采纳、回复获赞、收到三连关怀），以及「学生账号」详情中的手动“修改积分”。调整仅影响后续奖励。</p>}
      {pages>0&&<div className="ops-line ops-bar"><select aria-label="每页数量" value={size} onChange={e=>{resize(+e.target.value);go(1)}}>{[10,20,50].map(n=><option key={n} value={n}>{n} 条 / 页</option>)}</select><div><button disabled={page<=1} onClick={()=>go(page-1)}>上一页</button> {page} / {pages} <button disabled={page>=pages} onClick={()=>go(page+1)}>下一页</button></div></div>}
    </>}
    </div>
    {modal&&<Modal wide={k==='posts'&&modal.state==null} close={()=>{if(!busy)open(null)}}>
      <div className="ops-line"><h3 id="ops-title">{modal.errors?'以下记录未更新':modal.state!=null?'确认'+verbs[k][modal.state]+' '+modal.rows.length+' 项？':isContent(k)?contentTabs[k]+'审查详情':tabs[k]}</h3><button disabled={busy} onClick={()=>open(null)}>关闭</button></div>
      {modal.errors?modal.errors.map(x=><p key={x}>{x}</p>):modal.state!=null?<><div className="ops-review">{modal.rows.map(x=><p key={x.id}>{k!=='users'&&!isContent(k)&&'#'+x.id+'　'}{title(k,x)} {k==='replies'&&x.content}</p>)}</div>
      {k==='users'&&!modal.state&&<p>停用后，相关学生将退出登录。</p>}
      <button className="primary" disabled={busy} onClick={()=>save({status:modal.state})}>{busy?'处理中…':'确认'+verbs[k][modal.state]}</button></>:k==='posts'?<PostReview key={r.id} row={r} busy={busy} onChangeStatus={(p,state)=>ask('posts',[p],state)}/>:<>
        <h3>{title(k,r)}</h3><small>{(k==='users'?[states.users[r.status],r.create_time]:[!isContent(k)&&r.id&&'#'+r.id,...meta(k,r),states[k]?.[r.status],r.create_time]).filter(Boolean).join(' · ')}</small>
        {r.content&&<p>{r.content}</p>}
        {k==='users'&&<GrantPanel key={r.id} user={r} refresh={refresh}/>}
        {k==='replies'&&r.post_id&&<ScorePanel key={r.id} id={r.post_id} replyId={r.id} onSaved={refresh}/>}
        {r.evidence&&<><strong>被举报内容</strong><blockquote>{r.evidence}</blockquote></>}
        {k==='reports'&&!r.status&&<div><button disabled={busy} onClick={()=>confirm('确认驳回举报并结案？')&&save({decision:'dismiss'})}>驳回举报</button><button className="primary" disabled={busy} onClick={()=>confirm('确认隐藏被举报内容并结案？')&&save({decision:'hide'})}>隐藏并结案</button></div>}
        {['points','categories'].includes(k)&&<form onSubmit={e=>{e.preventDefault();save({status:r.status,[r.action?'points':'sort']:Number(e.target.elements.amount.value)})}}><label>{r.action?'奖励积分':'板块排序'} <input required type="number" min="0" max={r.action?100:9999} name="amount" defaultValue={r.points??r.sort}/></label><button className="primary" disabled={busy}>保存</button></form>}
        {verbs[k]&&<button onClick={()=>ask(k,[r],1-r.status)}>{verbs[k][1-r.status]}</button>}
      </>}
    </Modal>}
  </section>
}
