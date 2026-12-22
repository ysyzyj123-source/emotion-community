import {ScorePanel} from './ReviewTools'
import {Evolution} from '../components/Evolution'
import {formatBeijing} from '../time'
import {warmModels} from '../api/post'
import Avatar from '../components/Avatar'
import request from '../api/request'
import { useEffect, useRef, useState } from 'react'
import { useParams, Link, useLocation } from 'react-router-dom'
import { collectPost, reactToReply } from '../api/user'
import { getPost } from '../api/post'
import { listReplies, createReply, deleteReply, pinReply } from '../api/reply'
import { getAuth } from '../store/auth'
import { ReplyIdentity } from './Rewards'
import HugActions from './HugActions'
import TeacherResponses from './TeacherResponses'
import { MediaComposer, MediaDisplay } from '../components/CommunityMedia'
import {Checkin,RelatedLink,intents,statuses} from '../components/MutualSupport'
import {visiblePostTags} from './postTags'
import DiscussionIcon, {DiscussionButton} from '../components/DiscussionIcon'
import './discussion.css'

function PostEditor({post, onCancel, onSaved}) {
  const [title, setTitle] = useState(post.title)
  const [content, setContent] = useState(post.content)
  const [tags, setTags] = useState(post.tags || '')
  const [isPrivate, setPrivate] = useState(Boolean(post.is_private))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  async function save(event) {
    event.preventDefault()
    if (saving) return
    if (post.is_private && !isPrivate && !window.confirm('公开后，社区用户可以看到此帖及原有回复。确定公开？')) return
    setSaving(true)
    setError('')
    try {
      await request.patch('/post/'+post.post_id, {title, content, tags, is_private:isPrivate}, {timeout:180000})
      await onSaved()
    } catch (err) {
      setError(err?.response?.data?.msg || '保存失败，请重试')
    } finally {
      setSaving(false)
    }
  }
  return <form className="compose" onSubmit={save}>
    <label>标题<input value={title} required maxLength={50} disabled={saving} onChange={e=>setTitle(e.target.value)}/></label>
    <label>正文<textarea value={content} rows={6} required={!post.media?.length} disabled={saving} onChange={e=>setContent(e.target.value)}/></label>
    <label>标签<input value={tags} maxLength={255} disabled={saving} onChange={e=>setTags(e.target.value)}/></label>
    <label><input type="checkbox" checked={isPrivate} disabled={saving} onChange={e=>setPrivate(e.target.checked)}/> 仅自己可见</label>
    {post.media?.length > 0 && <p>保存时保留原有附件。</p>}
    {error && <p role="alert">{error}</p>}
    <button disabled={saving}>{saving?'保存中…':'保存修改'}</button>
    <button type="button" disabled={saving} onClick={onCancel}>取消</button>
  </form>
}

function LongText({ text = '', maxLen = 180 }) {
  const [expanded, setExpanded] = useState(false)
  return <>{expanded || text.length <= maxLen ? text : text.slice(0, maxLen)+'…'}
    {text.length>maxLen && <button type="button" className="discussion-text-toggle" aria-expanded={expanded} onClick={()=>setExpanded(!expanded)}>{expanded?'收起':'展开全文'}</button>}
  </>
}

function ReplyRow({reply, actions, targetId, highlighted, children, nested=false}) {
  return <article id={`reply-${reply.reply_id}`} className={'discussion-row'+(nested?' nested':'')+(highlighted===reply.reply_id?' highlighted':'')+(targetId===reply.reply_id?' selected':'')}>
    <Avatar appearance={reply.appearance} className="discussion-avatar"/>
    <div className="discussion-body">
      <header className="discussion-identity">
        <ReplyIdentity appearance={reply.appearance} name={reply.author_nickname} showAvatar={false}/>
        {reply.is_mine&&<small>我</small>}
        {reply.pinned&&<small>楼主置顶</small>}
        {reply.adopted&&<small>楼主采纳</small>}
        {reply.result==='友善'&&<small>友善回应</small>}
      </header>
      {reply.reply_to_nickname&&<a className="discussion-recipient" href={'#reply-'+reply.parent_id} onClick={e=>{const target=document.getElementById('reply-'+reply.parent_id);if(target){e.preventDefault();target.scrollIntoView({block:'center'});target.animate([{outline:'2px solid var(--accent)'},{outline:'2px solid transparent'}],1200)}}}>回复 {reply.reply_to_nickname}</a>}
      {reply.content&&<p className={['reply-message',reply.appearance?.bubble?.id,reply.appearance?.font?.id].filter(Boolean).join(' ')}><LongText text={reply.content}/></p>}
      <MediaDisplay media={reply.media}/>
      <div className="discussion-footer"><time>{reply.create_time}</time>{actions(reply)}</div>
      {children}
    </div>
  </article>
}

function ReplyItem({reply, actions, targetId, highlighted, anchorReply}) {
  const [visible,setVisible]=useState(0)
  const [anchorSeen,setAnchorSeen]=useState(null)
  const children=reply.children||[]
  const anchorIndex=children.findIndex(c=>c.reply_id===anchorReply)
  useEffect(()=>{if(anchorIndex>=0)setVisible(v=>Math.max(v,anchorIndex+1));setAnchorSeen(anchorReply)},[anchorIndex,anchorReply])
  const shown=Math.max(visible,anchorSeen!==anchorReply?anchorIndex+1:0)
  return <ReplyRow reply={reply} actions={actions} targetId={targetId} highlighted={highlighted}>
    {children.length>0&&<div className="discussion-children">
      {children.slice(0,shown).map(c=><ReplyRow key={c.reply_id} reply={c} actions={actions} targetId={targetId} highlighted={highlighted} nested/>)}
      <div className="discussion-expand">
        {shown<children.length&&<button type="button" aria-expanded={shown>0} onClick={()=>setVisible(shown+10)}><DiscussionIcon name="down"/>{shown?'再展开':'展开'} {children.length-shown} 条回复</button>}
        {shown>0&&<button type="button" onClick={()=>setVisible(0)}><DiscussionIcon name="up"/>收起回复</button>}
      </div>
    </div>}
  </ReplyRow>
}

const threadPinned = r => r.pinned || r.children?.some(child => child.pinned)

export default function PostDetail() {
  const { id } = useParams()
  const [post, setPost] = useState(null)
  const [editing, setEditing] = useState(false)
  const { hash, state } = useLocation()
  useEffect(()=>{
    if(!post)return
    if(hash==='#responses') document.getElementById('responses')?.scrollIntoView()
    else if(hash==='#checkin') document.getElementById('checkin')?.scrollIntoView()
    else if(!hash) window.scrollTo(0,0)
  },[post?.post_id,hash])
  const replyAnchor = /^#reply-([1-9][0-9]*)$/.exec(hash)
  const highlighted = replyAnchor ? Number(replyAnchor[1]) : null
  const lastAnchor = useRef('')
  const [progressDraft, setProgressDraft] = useState(null)
  const [highlightActive, setHighlightActive] = useState(false)

  const [replies, setReplies] = useState([])
  const [atmosphere, setAtmosphere] = useState(null)
  const [review, setReview] = useState(null)
  const [replyContent, setReplyContent] = useState('')
  const [replyMedia, setReplyMedia] = useState([])
  const [recording, setRecording] = useState(false)
  const [replyTarget, setReplyTarget] = useState(null)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [justRepliedId, setJustRepliedId] = useState(null) // 本次进入刚回复的id(临时置顶,仅本会话)
  const textareaRef = useRef(null)
  const [expanded,expand]=useState(false)
  const [attachments,setAttachments]=useState(false)
  const dockRef=useRef(null)
  const [dockHeight,setDockHeight]=useState(0)
  useEffect(()=>{
    const dock=dockRef.current
    if(!dock)return
    const measure=()=>setDockHeight(dock.offsetHeight)
    measure()
    const observer=new ResizeObserver(measure)
    observer.observe(dock)
    return ()=>observer.disconnect()
  },[post?.post_id])

  useEffect(() => { setReview(null) }, [id, replyContent, replyTarget])
  const [busy, setBusy] = useState(false)
  const [warmIds, setWarmIds] = useState(null)
  const sequence = useRef(0)
  const load = async () => {
    const seq = ++sequence.current
    try {
      const p = await getPost(id)
      const r = p.data.is_private ? null : await listReplies(id)
      if (sequence.current !== seq) return
      setPost(p.data)
      setAtmosphere(r?.data?.atmosphere)
      const rows = r?.data?.items || []
      rows.sort((a, b) => Number(Boolean(threadPinned(b))) - Number(Boolean(threadPinned(a))) ||
        Number(Boolean(b.adopted || b.children?.some(c => c.adopted))) -
        Number(Boolean(a.adopted || a.children?.some(c => c.adopted))) ||
        Number(!!b.warm_relevant) - Number(!!a.warm_relevant))
      setReplies(rows)
    } catch (err) {
      if (sequence.current === seq) {
        setPost(null)
        setReplies([])
        setError(err?.response?.data?.msg || '加载失败')
      }
    }
  }

  // 删除评论：本人 或 老师/管理员 可见删除按钮
  const auth = getAuth()
  useEffect(() => {
    let active = true
    setWarmIds(null)
    if (auth?.role === 'student') request.get('/wellbeing/favorites').then(r => {
      if (active) setWarmIds(new Set(r.data.items.map(x => x.reply_id)))
    }).catch(() => {})
    return () => { active = false }
  }, [id, auth?.role])
  const canDelete = (r) => r.is_mine || auth?.role === 'teacher' || auth?.role === 'admin'

  const handleDelete = async (replyId) => {
    if (!window.confirm('确定删除这条评论及其所有子回复吗？')) return
    try {
      await deleteReply(replyId)
      setReplyTarget(null)
      load()
    } catch (err) {
      alert(err?.response?.data?.msg || '删除失败')
    }
  }

  useEffect(() => {
    setPost(null)
    setEditing(false)
    setReplies([])
    setError('')
    setMsg('')
    setReplyTarget(null)
    try{setReplyContent(sessionStorage.getItem('reply-draft-'+auth?.userId+'-'+id)||'')}catch{setReplyContent('')}
    setReplyMedia([])
    setAttachments(false)
    expand(false)
    setProgressDraft(null)
    setJustRepliedId(null)
    lastAnchor.current = ''
    load()
    return () => { sequence.current++ }
  }, [id])

  useEffect(() => {
    if (post?.is_mine && !post.is_private && post.post_id === Number(id)) request.put(`/post/${id}/return`).catch(() => {})
  }, [id, post?.is_mine, post?.is_private, post?.post_id])

  const missingReply = !!(post && highlighted && !replies.some(r =>
    r.reply_id === highlighted || r.children?.some(child => child.reply_id === highlighted)))
  useEffect(() => {
    if (!post || (!highlighted && hash !== '#progress')) {
      lastAnchor.current = ''
      return
    }
    const anchor = `${id}${hash}`
    if (lastAnchor.current === anchor || missingReply) return
    const element = document.getElementById(highlighted ? `reply-${highlighted}` : 'progress')
    if (!element) return
    lastAnchor.current = anchor
    element.scrollIntoView({ block: 'center', behavior: 'smooth' })
    setHighlightActive(true)
  }, [id, hash, post, replies, highlighted, missingReply])

  useEffect(() => {
    if (!highlightActive) return
    const timer = setTimeout(() => setHighlightActive(false), 2500)
    return () => clearTimeout(timer)
  }, [highlightActive, id, hash])

  async function interact(task) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      await task()
      await load()
    } catch (e) {
      setError(e.response?.data?.msg || '操作失败，请重试')
    } finally {
      setBusy(false)
    }
  }

  async function report(event,target_type,target_id){
    event.stopPropagation()
    const reason=prompt('请说明举报原因（最多 255 字）')
    if(!reason?.trim())return
    try{
      await request.post('/user/reports',{target_type,target_id:Number(target_id),reason})
      setMsg('举报已提交')
    }catch(e){alert(e.response?.data?.msg||'提交失败')}
  }
  async function withdraw(){
    if(!confirm('删除后帖子和讨论将不再公开，审核记录保留。确定删除？'))return
    try{await request.delete('/post/'+id);location.assign('/')}
    catch(e){alert(e.response?.data?.msg||'删除失败')}
  }
  const actions = r => <div className="reply-actions">
    {auth?.role==='student'&&<DiscussionButton icon="reply" label="回复" onClick={()=>onReplyTarget(r.reply_id,r.content||'',r.author_nickname)}/>}
    {Object.entries({warm:'感到温暖'}).map(([kind,label])=>{
      const active=!!r.my_reactions?.includes(kind), count=r.reactions?.[kind]||0
      return auth?.role==='student'&&!r.is_mine?<DiscussionButton key={kind} icon={kind} label={label} count={count} active={active} disabled={busy} onClick={()=>interact(()=>request({url:`/reply/${r.reply_id}/reaction/${kind}`,method:active?'delete':'put'}))}/>:count>0?<span className="discussion-count" key={kind} title={label} aria-label={label+' '+count}><DiscussionIcon name={kind}/>{count}</span>:null
    })}
    {auth?.role === 'student' && warmIds && <DiscussionButton icon="bookmark" label={warmIds.has(r.reply_id)?'取消温暖收藏':'温暖收藏'} disabled={busy} active={warmIds.has(r.reply_id)} onClick={()=>interact(async()=>{
      const path='/wellbeing/favorites/'+r.reply_id
      if(warmIds.has(r.reply_id)) { await request.delete(path);setWarmIds(prev=>{const next=new Set(prev);next.delete(r.reply_id);return next}) }
      else { await request.put(path,{});setWarmIds(prev=>new Set([...prev,r.reply_id])) }
    })}/>}
    {r.can_pin && <DiscussionButton icon="pin" label={r.pinned?'取消置顶':'置顶'} disabled={busy} active={!!r.pinned} onClick={()=>interact(()=>pinReply(r.reply_id,!r.pinned))}/>}
    {r.can_adopt&&<DiscussionButton icon="adopt" label="这条对我有帮助（采纳）" disabled={busy} onClick={()=>{if(window.confirm('将这条回复标记为有帮助？每篇帖子只能标记一条，确认后不能更换。'))interact(()=>reactToReply(r.reply_id,'adopt',true))}}/>}
    {auth?.role==='student'&&!r.is_mine&&<DiscussionButton icon="flag" label="举报" onClick={e=>report(e,'reply',r.reply_id)}/>}
    {canDelete(r)&&<DiscussionButton icon="trash" label="删除回复" onClick={()=>handleDelete(r.reply_id)}/>}
  </div>

  const handleReply = async (e, confirmation) => {
    e.preventDefault()
    setMsg('')
    setError('')
    if ((review && !confirmation) || submitting || recording || (!replyContent.trim() && !replyMedia.length)) return
    setSubmitting(true)
    try {
      const res = await createReply(id, replyContent, replyTarget?.reply_id, replyMedia, confirmation)
      try{sessionStorage.removeItem('reply-draft-'+auth?.userId+'-'+id)}catch{}
      expand(false)
      setAttachments(false)
      textareaRef.current?.blur()
      setReplyContent('')
      setReplyMedia([])
      setReplyTarget(null)
      setMsg(res.data?.result === '攻击'
        ? '回复已发布。系统提示措辞可能引起误解，请检查是否需要调整。'
          : res.data?.reply_points ? '回复已发布，积分 +' + res.data.reply_points : '回复已发布')
      // 记录刚回复的id，用于临时置顶（仅本次会话）
      if (res?.data?.reply_id || res?.reply_id) {
        setJustRepliedId(res?.data?.reply_id || res?.reply_id)
      }
      load()
    } catch (err) {
      if (err.response?.status === 409 && err.response.data.confirmation) {
        setReview(err.response.data)
      } else {
        setError(err?.response?.data?.msg || '回复失败')
      }
    } finally {
      setSubmitting(false)
    }
  }

  const onReplyTarget = (replyId, content, author) => {
    const isSame = replyId === replyTarget?.reply_id
    setReplyTarget(isSame ? null : { reply_id: replyId, content, author })
    if (!isSame) textareaRef.current?.focus({preventScroll:true})
  }

  if (error && !post) return <p style={{ color: '#e74c3c' }}>{error}</p>
  if (!post) return <div role="status" className="loading-lines" aria-label="正在加载帖子"><i/><i/><i/></div>

  return (
    <div className="thread">
      <Link to={state?.source||'/'} state={{anchor:state?.anchor}}>← 返回社区</Link>
      <h2>{post.title}</h2>
      {post.is_private && <p>私密 · 仅自己可见</p>}
      {post.is_mine && <button type="button" disabled={editing} onClick={()=>setEditing(true)}>编辑帖子</button>}
      {editing && post.is_mine && <PostEditor key={id} post={post} onCancel={()=>setEditing(false)}
        onSaved={async()=>{setEditing(false); await load()}}/>}
      <div className="byline"><Avatar appearance={post.appearance}/><div><strong>{post.author_nickname || (post.is_mine ? auth?.name : "")}</strong><time>{post.create_time}　{post.category}</time></div>
      <span className="tools">
      {!post.is_private&&auth?.role==="student"&&<DiscussionButton icon="reply" label="写回应" onClick={()=>textareaRef.current?.focus({preventScroll:true})}/>}
      {auth?.role==='student'&&(post.is_mine?<DiscussionButton icon="trash" label="删除帖子" disabled={editing} onClick={withdraw}/>:
        <DiscussionButton icon="flag" label="举报帖子" onClick={e=>report(e,'post',id)}/>)}
      {!post.is_private && auth?.role === 'student' && <DiscussionButton icon="bookmark" label={post.collected?'取消收藏帖子':'收藏帖子'} disabled={busy} active={!!post.collected} onClick={()=>interact(()=>collectPost(id,!post.collected))}/>}
      </span></div>
      <p style={{ whiteSpace: 'pre-wrap', lineHeight: 1.8 }}>{post.content}</p>
      <MediaDisplay media={post.media} />
      {['teacher','admin'].includes(auth?.role)&&!post.is_private&&<ScorePanel key={id} id={id} onSaved={load}/>}
      {post.is_private && error && <p role="alert">{error}</p>}
      {!post.is_private && <>
      {auth?.role === 'student' && <HugActions key={id} postId={id} own={post.is_mine}/>}
      <section id="progress" aria-label="求助进展" style={{ scrollMarginTop: 80, margin: '16px 0',
        padding: 12, border: '1px solid var(--border)', borderRadius: 8 }}>
        {!!post.support_intent&&<span className="mutual-badge">{intents[post.support_intent]}</span>}
        {(post.support_status||post.seeking_support!=null)&&<strong>{statuses[post.support_status]||(post.seeking_support?'还想听建议':'已告一段落')}</strong>}
        {post.progress_text && <div>
          <h3>楼主进展</h3>
          <p style={{ whiteSpace: 'pre-wrap' }}>{post.progress_text}</p>
          <small>{formatBeijing(post.progress_at)}</small>
        </div>}
        {hash === '#progress' && !post.progress_text && <p>当前没有公开的进展。</p>}
        {post.is_mine && <>
          <button disabled={busy} onClick={() => interact(() => request.put(`/post/${id}/progress`, {
            seeking_support: !post.seeking_support,
          }))}>{post.seeking_support ? '告一段落' : '开始征求建议'}</button>
          <button disabled={busy} onClick={() => setProgressDraft(post.progress_text || '')}>补充进展</button>
          {progressDraft !== null && <form onSubmit={e => {
            e.preventDefault()
            interact(async () => {
              await request.put(`/post/${id}/progress`, { text: progressDraft }, {timeout:75000})
              setProgressDraft(null)
            })
          }}>
            <textarea aria-label="楼主进展" maxLength={200} rows={3} value={progressDraft}
              onChange={e => setProgressDraft(e.target.value)} />
            <button disabled={busy}>{!progressDraft.trim() && post.progress_text ? '清除进展' : '发布进展'}</button>
            <button type="button" disabled={busy} onClick={() => setProgressDraft(null)}>取消</button>
          </form>}
        </>}
        {auth?.role === 'student' && !post.is_mine && <button disabled={busy} aria-pressed={post.following}
          onClick={() => interact(() => post.following ? request.delete(`/post/${id}/follow`) : request.put(`/post/${id}/follow`))}>
          {post.following ? '取消关注进展' : '关注进展'}
        </button>}
      </section>
      {post.is_mine&&post.checkin&&<Checkin key={id+'-'+post.checkin.stage+'-'+post.checkin.due} post={post} onSaved={load}/>}
      {(post.is_mine||auth?.role==='teacher')&&<Evolution key={id} id={id} revision={post} owner={post.is_mine}/>}
      {auth?.role==='student'&&<RelatedLink postId={post.post_id}/>}

      <div style={{ display: 'flex', gap: 12, marginTop: 12, alignItems: 'center' }}>
        {auth?.role !== "student" && <><span style={{ color: post.sentiment === '负向' ? '#e74c3c' : '#2e8b57' }}>情感：{post.sentiment}</span>
        <span style={{ color: post.emergency === '紧急' ? '#d33' : '#999' }}>紧急程度：{post.emergency}</span>

        <span style={{ fontWeight: 600, color: post.emotion_value >= 0 ? '#2e8b57' : '#e74c3c' }}>
          情感值：{post.emotion_value}
        </span></>}
        {post.topic_label && <span>话题：{post.topic_label}</span>}
      </div>

      {/* AI 情绪变化（动态社区情感） */}
      {auth?.role !== "student" && post.dynamic_sentiment && (
        <div style={{ marginTop: 12, padding: 12, border: '1px solid var(--border)', borderRadius: 6, background: 'var(--soft)' }}>
          <div style={{ fontWeight: 600, marginBottom: 8 }}>AI 情绪变化</div>
          <div style={{ display: 'flex', gap: 24, fontSize: 13, flexWrap: 'wrap' }}>
            <span>原帖表达：<b>{post.dynamic_sentiment.initial_valence}</b></span>
            <span>讨论氛围：<b style={{ color: post.dynamic_sentiment.current_valence >= 0 ? '#2e8b57' : '#e74c3c' }}>{post.dynamic_sentiment.current_valence}</b></span>
            <span>回复表达：{post.dynamic_sentiment.comment_valence}</span>
            <span>变化：<b>{post.dynamic_sentiment.delta > 0 ? `+${post.dynamic_sentiment.delta.toFixed(2)}` : post.dynamic_sentiment.delta.toFixed(2)}</b></span>
            <span>趋势：<b style={{ color: post.dynamic_sentiment.trend === 'improved' ? '#2e8b57' : post.dynamic_sentiment.trend === 'worsened' ? '#d33' : '#888' }}>
              {{ improved: '讨论更积极', stable: '基本稳定', worsened: '讨论更消极' }[post.dynamic_sentiment.trend]}
            </b></span>
          </div>
          {/* 横向刻度 [-1, 1] */}
          <div style={{ marginTop: 10, position: 'relative', height: 24 }}>
            <div style={{ position: 'absolute', left: 0, right: 0, top: '50%', height: 3, background: 'linear-gradient(to right,#e74c3c,#ccc,#2e8b57)', transform: 'translateY(-50%)' }} />
            {(() => { const v = Math.max(-1, Math.min(1, post.dynamic_sentiment.current_valence)); const pct = ((v + 1) / 2) * 100; return (
              <div style={{ position: 'absolute', left: `${pct}%`, top: 0, transform: 'translateX(-50%)', textAlign: 'center' }}>
                <div style={{ width: 10, height: 10, background: '#333', borderRadius: '50%', margin: '0 auto' }} />
                <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 2 }}>{v.toFixed(2)}</div>
              </div>
            ) })()}
          </div>
        </div>
      )}
      {visiblePostTags(post.tags) && (
        <p style={{ color: 'var(--accent)', fontSize: 13, marginTop: 6 }}>{visiblePostTags(post.tags)}</p>
      )}

      {post.is_warning && (
        <p style={{ color: '#d33', marginTop: 12, padding: 10, border: '1px solid #f2c1c1', borderRadius: 4 }}>
          ⚠️ 该内容已获得关注，请友好回应
        </p>
      )}

      <hr style={{ margin: '24px 0' }} />

      {atmosphere?.assessed > 0 && <div className="tone-summary">
        <strong>讨论氛围</strong>
        <span>已评估 {atmosphere.assessed} 条文字回应，其中 {atmosphere.friendly} 条友善</span>
        <progress aria-label="友善回应占比" max={atmosphere.assessed} value={atmosphere.friendly}/>
        <b>{Math.round(100 * atmosphere.friendly / atmosphere.assessed)}%</b>
      </div>}
      {missingReply && <p role="status">这条回复已删除或不可见。</p>}
      <TeacherResponses key={id} postId={id} role={auth?.role}/>
      <h3 id="responses">回应（{replies.reduce((n,r)=>n+1+(r.children?.length||0),0)}）</h3>
      {replies.length === 0 && <p style={{ color: 'var(--muted)' }}>还没有回复，来做第一个回应的人吧</p>}
      {(() => {
        // 本次进入刚回复的临时置顶（仅本会话，退出重进恢复原顺序）
        const list = [...replies]
        if (justRepliedId) {
          const idx = list.findIndex(r => r.reply_id === justRepliedId && !threadPinned(r))
          const start = list.filter(threadPinned).length
          if (idx > start) {
            const [self] = list.splice(idx, 1)
            list.splice(start, 0, self)
          }
        }
        return list.map((r) => (
          <ReplyItem actions={actions} key={r.reply_id} reply={r} anchorReply={highlighted||justRepliedId} highlighted={highlightActive ? highlighted : null} onReplyTarget={onReplyTarget} targetId={replyTarget?.reply_id} canDelete={canDelete} handleDelete={handleDelete} />
        ))
      })()}

      {auth?.role === "student" && <>
        <div className="discussion-spacer" aria-hidden="true" style={{height:dockHeight+12}}/>
        <form ref={dockRef} className={'respond reply-dock'+(expanded?' expanded':'')} onSubmit={handleReply}>
          {review && <section role="alert" className="tone-review">
            <strong>发送前，看看措辞</strong>
            <p>{review.msg}</p>
            <details><summary>参考表达</summary>我想听听你当时的感受。如果你愿意，我们可以一起想想下一步。</details>
            <button type="button" disabled={submitting} onClick={()=>{setReview(null);textareaRef.current?.focus()}}>继续修改</button>
            <button type="button" disabled={submitting||recording} onClick={e=>handleReply(e,review.confirmation)}>仍然发送</button>
          </section>}
          {replyTarget&&<div className="discussion-target"><span>回复 <b>{replyTarget.author}</b> · {replyTarget.content.slice(0,36)}</span><DiscussionButton icon="close" label="取消回复对象" onClick={()=>setReplyTarget(null)}/></div>}
          <div className="discussion-compose">
            <textarea readOnly={submitting} onFocus={()=>{expand(true);warmModels('reply')}} ref={textareaRef}
              onBlur={()=>{if(!replyContent.trim())expand(false)}}
              aria-label="写下你的回应" placeholder={replyTarget?'回复 '+replyTarget.author:'写下你的回应…'}
              value={replyContent} rows={expanded?2:1}
              onChange={e=>{setReplyContent(e.target.value);try{sessionStorage.setItem('reply-draft-'+auth?.userId+'-'+id,e.target.value)}catch{}}}
              onKeyDown={e=>{if((e.ctrlKey||e.metaKey)&&!e.nativeEvent.isComposing&&e.key==='Enter'){e.preventDefault();handleReply(e)}}}/>
            <DiscussionButton icon="attach" label="图片与语音附件" aria-expanded={attachments||replyMedia.length>0||recording} disabled={recording} onClick={()=>setAttachments(!attachments)}/>
            <button type="submit" className="discussion-send" title="发送回应" aria-label="发送回应" disabled={!!review||submitting||recording||(!replyContent.trim()&&!replyMedia.length)}>{submitting?<span>发送中</span>:<DiscussionIcon name="send"/>}</button>
          </div>
          <div className="discussion-attachments" hidden={!attachments&&!replyMedia.length&&!recording}><MediaComposer key={id} media={replyMedia} setMedia={setReplyMedia} disabled={submitting} onRecording={setRecording}/></div>
          {msg&&<p role="status">{msg}</p>}
          {error&&<p role="alert" className="discussion-error">{error}</p>}
        </form>
      </>}
      {auth?.role !== "student" && error && <p role="alert">{error}</p>}
      </>}
    </div>
  )
}
