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

// 长文本展开（>50字，自动换行）
function LongText({ text, maxLen = 50 }) {
  const [expanded, setExpanded] = useState(false)
  if (text.length <= maxLen) {
    return <span style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-all' }}>{text}</span>
  }
  return (
    <>
      <span style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-all' }}>
        {expanded ? text : text.slice(0, maxLen) + '...'}
      </span>
      <span onClick={e => {e.stopPropagation();setExpanded(!expanded)}} style={{ color: 'var(--accent)', cursor: 'pointer', marginLeft: 4, fontSize: 12 }}>
        {expanded ? '收起' : '展开全文'}
      </span>
    </>
  )
}

// 主楼（顶层评论）+ 主楼下的回复（两层，不递归）
function ReplyItem({ reply, actions, onReplyTarget, targetId, canDelete, handleDelete, highlighted, anchorReply }) {
  const [visible, setVisible] = useState(3) // 默认显示3条，展开分10条一档
  const children = reply.children || []
  const highlightedChild = children.findIndex(child => child.reply_id === anchorReply)
  const shown = Math.max(visible, highlightedChild + 1)

  return (
    <div id={`reply-${reply.reply_id}`} style={{ border: '1px solid var(--border)', padding: 10, marginBottom: 8,
      borderRadius: 4, scrollMarginTop: 80, outline: highlighted === reply.reply_id ? '2px solid #4a90d9' : undefined }}>
      <header className="reply-head"><ReplyIdentity appearance={reply.appearance} name={reply.author_nickname}/>{reply.is_mine&&<b>我</b>}<time>{reply.create_time}</time></header>
      <p
        className={["reply-message", reply.appearance?.bubble?.id, reply.appearance?.font?.id].filter(Boolean).join(' ')}
        style={{
          margin: '0 0 4px',
          background: targetId === reply.reply_id ? 'var(--mist)' : undefined,
          padding: '2px 6px', borderRadius: 4,
          whiteSpace: 'pre-wrap', wordBreak: 'break-all',
        }}
      >
        <LongText text={reply.content} />
      </p>
      <MediaDisplay media={reply.media} />
      <span style={{ fontSize: 12, color: 'var(--muted)' }}>
        {actions(reply)}
        {canDelete(reply) && (
          <span onClick={(e) => { e.stopPropagation(); handleDelete(reply.reply_id) }}
                style={{ color: '#d33', cursor: 'pointer', marginLeft: 8 }}>删除</span>
        )}
      </span>

      {/* 主楼下的回复（平铺，不递归；默认3条，展开每次最多10条，再多余继续折叠） */}
      {children.length > 0 && (
        <div style={{ marginTop: 8, paddingLeft: 12, borderLeft: '2px solid #eee' }}>
          {children.slice(0, shown).map((c) => (
            <div key={c.reply_id} id={`reply-${c.reply_id}`} style={{ padding: '4px 0', scrollMarginTop: 80,
              outline: highlighted === c.reply_id ? '2px solid #4a90d9' : undefined }}>
              <header className="reply-head"><ReplyIdentity appearance={c.appearance} name={c.author_nickname}/>{c.is_mine&&<b>我</b>}{c.reply_to_nickname&&<a href={'#reply-'+c.parent_id} onClick={e=>{const target=document.getElementById('reply-'+c.parent_id);if(target){e.preventDefault();target.scrollIntoView({block:'center'});target.animate([{outline:'2px solid var(--accent)'},{outline:'2px solid transparent'}],1200)}}}>回复 {c.reply_to_nickname}</a>}<time>{c.create_time}</time></header>
              <p
                className={["reply-message", c.appearance?.bubble?.id, c.appearance?.font?.id].filter(Boolean).join(' ')}
                style={{ margin: '0 0 2px', background: targetId === c.reply_id ? 'var(--mist)' : undefined, padding: '2px 6px', borderRadius: 4, whiteSpace: 'pre-wrap', wordBreak: 'break-all' }}
              >
                <LongText text={c.content} />
              </p>
              <MediaDisplay media={c.media} />
              <span style={{ fontSize: 12, color: 'var(--muted)' }}>
                {actions(c)}
                {canDelete(c) && (
                  <span onClick={(e) => { e.stopPropagation(); handleDelete(c.reply_id) }}
                        style={{ color: '#d33', cursor: 'pointer', marginLeft: 8 }}>删除</span>
                )}
              </span>
            </div>
          ))}
          {shown < children.length && (
            <span onClick={() => setVisible(shown + 10)} style={{ color: 'var(--accent)', cursor: 'pointer', fontSize: 12 }}>
              展开{Math.min(10, children.length - shown)}条回复 ▾
            </span>
          )}
          {visible >= children.length && children.length > 3 && (
            <span onClick={() => setVisible(3)} style={{ color: 'var(--accent)', cursor: 'pointer', fontSize: 12 }}>
              收起 ▴
            </span>
          )}
        </div>
      )}
    </div>
  )
}

const threadPinned = r => r.pinned || r.children?.some(child => child.pinned)

export default function PostDetail() {
  const { id } = useParams()
  const [post, setPost] = useState(null)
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

  const [busy, setBusy] = useState(false)
  const [warmIds, setWarmIds] = useState(null)
  const sequence = useRef(0)
  const load = async () => {
    const seq = ++sequence.current
    try {
      const [p, r] = await Promise.all([getPost(id), listReplies(id)])
      if (sequence.current !== seq) return
      setPost(p.data)
      const rows = r.data.items || []
      rows.sort((a, b) => Number(Boolean(threadPinned(b))) - Number(Boolean(threadPinned(a))) ||
        Number(Boolean(b.adopted || b.children?.some(c => c.adopted))) -
        Number(Boolean(a.adopted || a.children?.some(c => c.adopted))))
      setReplies(rows)
    } catch (err) {
      if (sequence.current === seq) setError(err?.response?.data?.msg || '加载失败')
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
    setReplies([])
    setError('')
    setMsg('')
    setReplyTarget(null)
    try{setReplyContent(sessionStorage.getItem('reply-draft-'+auth?.userId+'-'+id)||'')}catch{setReplyContent('')}
    setReplyMedia([])
    setProgressDraft(null)
    setJustRepliedId(null)
    lastAnchor.current = ''
    load()
    return () => { sequence.current++ }
  }, [id])

  useEffect(() => {
    if (post?.is_mine && post.post_id === Number(id)) request.put(`/post/${id}/return`).catch(() => {})
  }, [id, post?.is_mine, post?.post_id])

  const missingReply = !!(post && highlighted && !replies.some(r =>
    r.reply_id === highlighted || r.children.some(child => child.reply_id === highlighted)))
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
  const actions = r => <span className="reply-actions">
    {auth?.role==="student"&&<button onClick={()=>onReplyTarget(r.reply_id,r.content||'',r.author_nickname)}>回复</button>}
    {auth?.role==='student'&&!r.is_mine&&<button onClick={e=>report(e,'reply',r.reply_id)}>举报</button>}
    {auth?.role === 'student' && warmIds && <button disabled={busy} aria-pressed={warmIds.has(r.reply_id)} onClick={()=>interact(async()=>{
      const path='/wellbeing/favorites/'+r.reply_id
      if(warmIds.has(r.reply_id)) { await request.delete(path);setWarmIds(prev=>{const next=new Set(prev);next.delete(r.reply_id);return next}) }
      else { await request.put(path,{});setWarmIds(prev=>new Set([...prev,r.reply_id])) }
    })}>{warmIds.has(r.reply_id)?'已温暖收藏':'温暖收藏'}</button>}
    {r.adopted && <strong>楼主标记为有帮助</strong>}
    {r.pinned && <strong>楼主置顶</strong>}
    {r.can_pin && <button disabled={busy} aria-pressed={r.pinned}
      onClick={() => interact(() => pinReply(r.reply_id, !r.pinned))}>
      {r.pinned ? '取消置顶' : '置顶'}
    </button>}
    {r.result === '友善' && <span>友善回应</span>}
    {Object.entries({warm:'感到温暖',helpful:'很有帮助',resonate:'深有共鸣'}).map(([kind,label])=>{
      const active=r.my_reactions?.includes(kind);const count=r.reactions?.[kind]||0
      return auth?.role==='student'&&!r.is_mine?<button key={kind} disabled={busy} aria-pressed={!!active} onClick={()=>interact(()=>request({url:`/reply/${r.reply_id}/reaction/${kind}`,method:active?'delete':'put'}))}>{label}{count?` ${count}`:''}</button>:count>0?<span key={kind}>{label} {count}</span>:null
    })}
    {r.can_adopt && <button disabled={busy} onClick={() => {
      if (window.confirm('将这条回复标记为有帮助？每篇帖子只能标记一条，确认后不能更换。'))
        interact(() => reactToReply(r.reply_id,'adopt',true))
    }}>这条对我有帮助</button>}
  </span>

  const handleReply = async (e) => {
    e.preventDefault()
    setMsg('')
    setError('')
    if (submitting || recording || (!replyContent.trim() && !replyMedia.length)) return
    setSubmitting(true)
    try {
      const res = await createReply(id, replyContent, replyTarget?.reply_id, replyMedia)
      try{sessionStorage.removeItem('reply-draft-'+auth?.userId+'-'+id)}catch{}
      expand(false)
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
      setError(err?.response?.data?.msg || '回复失败')
    } finally {
      setSubmitting(false)
    }
  }

  const onReplyTarget = (replyId, content, author) => {
    const isSame = replyId === replyTarget?.reply_id
    setReplyTarget(isSame ? null : { reply_id: replyId, content, author })
    if (!isSame) {
      // 点击评论后：聚焦输入框，用户可直接打字
      if(matchMedia('(max-width:760px)').matches){expand(true);textareaRef.current?.focus();return}
      setTimeout(() => {
        if (textareaRef.current) {
          textareaRef.current.focus()
          textareaRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' })
        }
      }, 50)
    }
  }

  if (error && !post) return <p style={{ color: '#e74c3c' }}>{error}</p>
  if (!post) return <div role="status" className="loading-lines" aria-label="正在加载帖子"><i/><i/><i/></div>

  return (
    <div className="thread">
      <Link to={state?.source||'/'} state={{anchor:state?.anchor}}>← 返回社区</Link>
      <h2>{post.title}</h2>
      <div className="byline"><Avatar appearance={post.appearance}/><div><strong>{post.author_nickname}</strong><time>{post.create_time}　{post.category}</time></div>
      <span className="tools">
      {auth?.role==="student"&&<button onClick={()=>{textareaRef.current?.focus();if(!matchMedia('(max-width:760px)').matches)textareaRef.current?.scrollIntoView({block:"center"})}}>写回应</button>}
      {auth?.role==='student'&&(post.is_mine?<button onClick={withdraw}>删除帖子</button>:
        <button onClick={e=>report(e,'post',id)}>举报帖子</button>)}
      {auth?.role === 'student' && <button className="collect-action" disabled={busy}
        aria-pressed={post.collected} onClick={()=>interact(()=>collectPost(id,!post.collected))}>
        {post.collected ? '★ 已收藏' : '☆ 收藏帖子'}</button>}
      </span></div>
      <p style={{ whiteSpace: 'pre-wrap', lineHeight: 1.8 }}>{post.content}</p>
      <MediaDisplay media={post.media} />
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
              await request.put(`/post/${id}/progress`, { text: progressDraft })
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
      {post.is_mine&&post.checkin&&<Checkin key={id} post={post} onSaved={load}/>}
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

      {missingReply && <p role="status">这条回复已删除或不可见。</p>}
      <TeacherResponses key={id} postId={id} role={auth?.role}/>
      <h3 id="responses">回应（{replies.reduce((n,r)=>n+1+r.children.length,0)}）</h3>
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
          <ReplyItem actions={actions} key={r.reply_id} reply={r} anchorReply={highlighted} highlighted={highlightActive ? highlighted : null} onReplyTarget={onReplyTarget} targetId={replyTarget?.reply_id} canDelete={canDelete} handleDelete={handleDelete} />
        ))
      })()}

      {auth?.role === "student" && <form
        className={'respond'+(expanded?' expanded':'')} onSubmit={handleReply}
      >
        {replyTarget && (
          <p style={{ color: 'var(--muted)', fontSize: 13, marginBottom: 6 }}>
            正在回复 {replyTarget.author}「{replyTarget.content.length > 20 ? replyTarget.content.slice(0, 20) + '...' : replyTarget.content}」
            <span onClick={() => setReplyTarget(null)} style={{ color: 'var(--accent)', cursor: 'pointer', marginLeft: 8 }}>取消</span>
          </p>
        )}
        <div style={{ position: 'relative' }}>
          <textarea
            onFocus={()=>{expand(true);warmModels('reply')}} ref={textareaRef}
            placeholder={replyTarget ? '回复这条评论...' : '写下你的回应...'}
            value={replyContent}
            rows={3}
            onChange={e=>{setReplyContent(e.target.value);try{sessionStorage.setItem('reply-draft-'+auth?.userId+'-'+id,e.target.value)}catch{}}}
            onKeyDown={(e) => {
              // Ctrl+Enter 发送；Enter 单独换行
              if ((e.ctrlKey || e.metaKey) && !e.nativeEvent.isComposing && e.key === 'Enter') {
                e.preventDefault()
                handleReply(e)
              }
            }}
            style={{ width: '100%', padding: '8px 40px 8px 12px', boxSizing: 'border-box', resize: 'none' }}
          />

        </div>
        <button type="button" className="phone-only fold" disabled={recording} onClick={()=>expand(!expanded)}>{expanded?'收起':'附件'}</button>
        <MediaComposer key={id} media={replyMedia} setMedia={setReplyMedia} disabled={submitting} onRecording={setRecording} />
        <div className="send-line"><small>以 {auth.name} 回应 · Ctrl + Enter 发送</small><button type="submit" disabled={submitting||recording||(!replyContent.trim()&&!replyMedia.length)}>{submitting?"发送中…":"发送回应"}</button></div>
        {msg && <p role="status">{msg}</p>}
        {error && <p style={{ color: '#e74c3c', margin: '6px 0 0' }}>{error}</p>}
      </form>}
      {auth?.role !== "student" && error && <p role="alert">{error}</p>}
    </div>
  )
}
