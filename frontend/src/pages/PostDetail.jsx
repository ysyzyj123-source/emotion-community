import request from '../api/request'
import { useEffect, useRef, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { collectPost, reactToReply } from '../api/user'
import { getPost } from '../api/post'
import { listReplies, createReply, deleteReply } from '../api/reply'
import { getAuth } from '../store/auth'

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
      <span onClick={() => setExpanded(!expanded)} style={{ color: '#3c8dff', cursor: 'pointer', marginLeft: 4, fontSize: 12 }}>
        {expanded ? '收起' : '展开全文'}
      </span>
    </>
  )
}

// 主楼（顶层评论）+ 主楼下的回复（两层，不递归）
function ReplyItem({ reply, actions, postId, onReplyTarget, targetId, canDelete, handleDelete }) {
  const [visible, setVisible] = useState(3) // 默认显示3条，展开分10条一档
  const children = reply.children || []

  return (
    <div style={{ border: '1px solid #eee', padding: 10, marginBottom: 8, borderRadius: 4 }}>
      {/* 主楼评论 */}
      <p
        onClick={() => onReplyTarget(reply.reply_id, reply.content)}
        style={{
          margin: '0 0 4px', cursor: 'pointer',
          background: targetId === reply.reply_id ? '#f0f7ff' : 'transparent',
          padding: '2px 6px', borderRadius: 4,
          whiteSpace: 'pre-wrap', wordBreak: 'break-all',
        }}
      >
        <LongText text={reply.content} />
      </p>
      <span style={{ fontSize: 12, color: '#999' }}>
        {reply.is_mine && <span style={{ color: '#2e8b57', fontWeight: 600, marginRight: 4 }}>[我]</span>}
        {reply.author_nickname}　{reply.create_time}
        {actions(reply)}
        {canDelete(reply) && (
          <span onClick={(e) => { e.stopPropagation(); handleDelete(reply.reply_id) }}
                style={{ color: '#d33', cursor: 'pointer', marginLeft: 8 }}>删除</span>
        )}
      </span>

      {/* 主楼下的回复（平铺，不递归；默认3条，展开每次最多10条，再多余继续折叠） */}
      {children.length > 0 && (
        <div style={{ marginTop: 8, paddingLeft: 12, borderLeft: '2px solid #eee' }}>
          {children.slice(0, visible).map((c) => (
            <div key={c.reply_id} style={{ padding: '4px 0' }}>
              <p
                onClick={() => onReplyTarget(c.reply_id, c.content)}
                style={{ margin: '0 0 2px', cursor: 'pointer', background: targetId === c.reply_id ? '#f0f7ff' : 'transparent', padding: '2px 6px', borderRadius: 4, whiteSpace: 'pre-wrap', wordBreak: 'break-all' }}
              >
                <LongText text={c.content} />
              </p>
              <span style={{ fontSize: 12, color: '#999' }}>
                {c.is_mine && <span style={{ color: '#2e8b57', fontWeight: 600, marginRight: 4 }}>[我]</span>}
                {c.author_nickname}　
                {c.reply_to_nickname && <span style={{ color: '#3c8dff' }}>回复@{c.reply_to_nickname}</span>}　{c.create_time}
                {actions(c)}
                {canDelete(c) && (
                  <span onClick={(e) => { e.stopPropagation(); handleDelete(c.reply_id) }}
                        style={{ color: '#d33', cursor: 'pointer', marginLeft: 8 }}>删除</span>
                )}
              </span>
            </div>
          ))}
          {visible < children.length && (
            <span onClick={() => setVisible(v => v + 10)} style={{ color: '#3c8dff', cursor: 'pointer', fontSize: 12 }}>
              展开{Math.min(10, children.length - visible)}条回复 ▾
            </span>
          )}
          {visible >= children.length && children.length > 3 && (
            <span onClick={() => setVisible(3)} style={{ color: '#3c8dff', cursor: 'pointer', fontSize: 12 }}>
              收起 ▴
            </span>
          )}
        </div>
      )}
    </div>
  )
}

export default function PostDetail() {
  const { id } = useParams()
  const [post, setPost] = useState(null)
  const [replies, setReplies] = useState([])
  const [replyContent, setReplyContent] = useState('')
  const [replyTarget, setReplyTarget] = useState(null)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [justRepliedId, setJustRepliedId] = useState(null) // 本次进入刚回复的id(临时置顶,仅本会话)
  const textareaRef = useRef(null)

  const [busy, setBusy] = useState(false)
  const sequence = useRef(0)
  const load = async () => {
    const seq = ++sequence.current
    try {
      const [p, r] = await Promise.all([getPost(id), listReplies(id)])
      if (sequence.current !== seq) return
      setPost(p.data)
      const rows = r.data.items || []
      rows.sort((a,b) => Number(b.adopted || b.children?.some(c=>c.adopted) || false) -
                         Number(a.adopted || a.children?.some(c=>c.adopted) || false))
      setReplies(rows)
    } catch (err) {
      if (sequence.current === seq) setError(err?.response?.data?.msg || '加载失败')
    }
  }

  // 删除评论：本人 或 老师/管理员 可见删除按钮
  const auth = getAuth()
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
    setReplyContent('')
    load()
    return () => { sequence.current++ }
  }, [id])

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
      alert('举报已提交，等待管理员审核')
    }catch(e){alert(e.response?.data?.msg||'提交失败')}
  }
  async function withdraw(){
    if(!confirm('删除后帖子和讨论将不再公开，审核记录保留。确定删除？'))return
    try{await request.delete('/post/'+id);location.assign('/')}
    catch(e){alert(e.response?.data?.msg||'删除失败')}
  }
  const actions = r => <span className="reply-actions">
    {auth?.role==='student'&&!r.is_mine&&<button onClick={e=>report(e,'reply',r.reply_id)}>举报</button>}
    {r.adopted && <strong>✓ 楼主采纳</strong>}
    {r.result === '友善' && <span>友善回应</span>}
    {auth?.role === 'student' && !r.is_mine
      ? <button disabled={busy} aria-pressed={r.liked}
          onClick={() => interact(() => reactToReply(r.reply_id,'like',!r.liked))}>
          {r.liked ? '已赞' : '点赞'} {r.like_count || 0}
        </button>
      : <span>赞 {r.like_count || 0}</span>}
    {r.can_adopt && <button disabled={busy} onClick={() => {
      if (window.confirm('将这条回复选为最佳回复？采纳后不能更换。'))
        interact(() => reactToReply(r.reply_id,'adopt',true))
    }}>采纳</button>}
  </span>

  const handleReply = async (e) => {
    e.preventDefault()
    setMsg('')
    setError('')
    if (submitting || !replyContent.trim()) return
    setSubmitting(true)
    try {
      const res = await createReply(id, replyContent, replyTarget?.reply_id)
      setReplyContent('')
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

  const onReplyTarget = (replyId, content) => {
    const isSame = replyId === replyTarget?.reply_id
    setReplyTarget(isSame ? null : { reply_id: replyId, content })
    if (!isSame) {
      // 点击评论后：聚焦输入框，用户可直接打字
      setTimeout(() => {
        if (textareaRef.current) {
          textareaRef.current.focus()
          textareaRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' })
        }
      }, 50)
    }
  }

  if (error && !post) return <p style={{ color: '#e74c3c' }}>{error}</p>
  if (!post) return <p>加载中...</p>

  return (
    <div style={{ paddingBottom: 220 }}>
      <p><Link to="/">← 返回列表</Link></p>
      <h2>{post.title}</h2>
      {auth?.role==='student'&&(post.is_mine?<button onClick={withdraw}>删除帖子</button>:
        <button onClick={e=>report(e,'post',id)}>举报帖子</button>)}
      {auth?.role === 'student' && <button className="collect-action" disabled={busy}
        aria-pressed={post.collected} onClick={()=>interact(()=>collectPost(id,!post.collected))}>
        {post.collected ? '★ 已收藏' : '☆ 收藏帖子'}</button>}
      <p style={{ color: '#888', fontSize: 13 }}>
        作者：{post.author_nickname}　{post.create_time}　板块：{post.category}
      </p>
      <p style={{ whiteSpace: 'pre-wrap', lineHeight: 1.8 }}>{post.content}</p>

      <div style={{ display: 'flex', gap: 12, marginTop: 12, alignItems: 'center' }}>
        <span style={{ color: post.sentiment === '负向' ? '#e74c3c' : '#2e8b57' }}>情感：{post.sentiment}</span>
        <span style={{ color: post.emergency === '紧急' ? '#d33' : '#999' }}>紧急程度：{post.emergency}</span>
        {post.topic_label && <span>话题：{post.topic_label}</span>}
        <span style={{ fontWeight: 600, color: post.emotion_value >= 0 ? '#2e8b57' : '#e74c3c' }}>
          情感值：{post.emotion_value}
        </span>
      </div>

      {/* AI 情绪变化（动态社区情感） */}
      {post.dynamic_sentiment && (
        <div style={{ marginTop: 12, padding: 12, border: '1px solid #e0e0e0', borderRadius: 6, background: '#fafafa' }}>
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
                <div style={{ fontSize: 11, color: '#666', marginTop: 2 }}>{v.toFixed(2)}</div>
              </div>
            ) })()}
          </div>
        </div>
      )}
      {post.tags && (
        <p style={{ color: '#3c8dff', fontSize: 13, marginTop: 6 }}>{post.tags}</p>
      )}

      {post.is_warning && (
        <p style={{ color: '#d33', marginTop: 12, padding: 10, border: '1px solid #f2c1c1', borderRadius: 4 }}>
          ⚠️ 该内容已获得关注，请友好回应
        </p>
      )}

      <hr style={{ margin: '24px 0' }} />

      <h3>回复（{replies.reduce((n,r)=>n+1+r.children.length,0)}）</h3>
      {replies.length === 0 && <p style={{ color: '#999' }}>还没有回复，来做第一个回应的人吧</p>}
      {(() => {
        // 本次进入刚回复的临时置顶（仅本会话，退出重进恢复原顺序）
        const list = [...replies]
        if (justRepliedId) {
          const idx = list.findIndex(r => r.reply_id === justRepliedId)
          if (idx > 0) {
            const [self] = list.splice(idx, 1)
            list.unshift(self)
          }
        }
        return list.map((r) => (
          <ReplyItem actions={actions} key={r.reply_id} reply={r} postId={id} onReplyTarget={onReplyTarget} targetId={replyTarget?.reply_id} canDelete={canDelete} handleDelete={handleDelete} />
        ))
      })()}

      {auth?.role === "student" && <form
        onSubmit={handleReply}
        style={{
          position: 'fixed', bottom: 16, left: 16, right: 16,
          background: '#fff', border: '1px solid #eee', borderRadius: 8,
          padding: 10, boxShadow: '0 2px 10px rgba(0,0,0,0.08)', zIndex: 10,
        }}
      >
        {replyTarget && (
          <p style={{ color: '#666', fontSize: 13, marginBottom: 6 }}>
            正在回复「{replyTarget.content.length > 20 ? replyTarget.content.slice(0, 20) + '...' : replyTarget.content}」
            <span onClick={() => setReplyTarget(null)} style={{ color: '#3c8dff', cursor: 'pointer', marginLeft: 8 }}>取消</span>
          </p>
        )}
        <div style={{ position: 'relative' }}>
          <textarea
            ref={textareaRef}
            placeholder={replyTarget ? '回复这条评论...' : '写下你的回应...'}
            value={replyContent}
            rows={3}
            onChange={(e) => setReplyContent(e.target.value)}
            onKeyDown={(e) => {
              // Ctrl+Enter 发送；Enter 单独换行
              if (e.ctrlKey && e.key === 'Enter') {
                e.preventDefault()
                handleReply(e)
              }
            }}
            style={{ width: '100%', padding: '8px 40px 8px 12px', boxSizing: 'border-box', resize: 'none' }}
          />
          {/* 右下角回车发送按钮 */}
          <button
            type="submit"
            title="发送 (Ctrl+Enter)"
            disabled={submitting}
            onClick={(e) => { e.preventDefault(); handleReply(e) }}
            style={{
              position: 'absolute', right: 8, bottom: 8,
              background: '#3c8dff', color: '#fff', border: 'none',
              borderRadius: 4, width: 28, height: 28, cursor: 'pointer',
              display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 16,
            }}
          >
            ⤶
          </button>
        </div>
        {msg && <p role="status">{msg}</p>}
        {error && <p style={{ color: '#e74c3c', margin: '6px 0 0' }}>{error}</p>}
      </form>}
      {auth?.role !== "student" && error && <p role="alert">{error}</p>}
    </div>
  )
}
