import { useEffect, useRef, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { getPost } from '../api/post'
import { listReplies, createReply } from '../api/reply'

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
function ReplyItem({ reply, postId, onReplyTarget, targetId }) {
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
        {reply.author_nickname}　{reply.create_time}
        {reply.result && `　[${reply.result}]`}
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
                {c.reply_to_nickname && <span style={{ color: '#3c8dff' }}>回复@{c.reply_to_nickname}</span>}　{c.create_time}
                {c.result && `　[${c.result}]`}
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
  const textareaRef = useRef(null)

  const load = () => {
    getPost(id).then((res) => setPost(res.data)).catch((err) => setError(err?.response?.data?.msg || '加载失败'))
    listReplies(id).then((res) => setReplies(res.data.items || [])).catch(() => {})
  }

  useEffect(load, [id])

  const handleReply = async (e) => {
    e.preventDefault()
    setMsg('')
    if (!replyContent.trim()) return
    setSubmitting(true)
    try {
      await createReply(id, replyContent, replyTarget?.reply_id)
      setReplyContent('')
      setReplyTarget(null)
      setMsg('回复成功')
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
    <div>
      <p><Link to="/">← 返回列表</Link></p>
      <h2>{post.title}</h2>
      <p style={{ color: '#888', fontSize: 13 }}>
        作者：{post.author_nickname}　{post.create_time}　板块：{post.category}
      </p>
      <p style={{ whiteSpace: 'pre-wrap', lineHeight: 1.8 }}>{post.content}</p>

      <div style={{ display: 'flex', gap: 12, marginTop: 12 }}>
        <span style={{ color: post.sentiment === '负向' ? '#e74c3c' : '#2e8b57' }}>情感：{post.sentiment}</span>
        <span style={{ color: post.emergency === '紧急' ? '#d33' : '#999' }}>紧急程度：{post.emergency}</span>
        {post.topic_label && <span>话题：{post.topic_label}</span>}
      </div>

      {post.is_warning && (
        <p style={{ color: '#d33', marginTop: 12, padding: 10, border: '1px solid #f2c1c1', borderRadius: 4 }}>
          ⚠️ 该内容已获得关注，请友好回应
        </p>
      )}

      <hr style={{ margin: '24px 0' }} />

      <h3>回复（{replies.length}）</h3>
      {replies.length === 0 && <p style={{ color: '#999' }}>还没有回复，来做第一个回应的人吧</p>}
      {replies.map((r) => (
        <ReplyItem key={r.reply_id} reply={r} postId={id} onReplyTarget={onReplyTarget} targetId={replyTarget?.reply_id} />
      ))}

      <form onSubmit={handleReply} style={{ marginTop: 16 }}>
        {replyTarget && (
          <p style={{ color: '#666', fontSize: 13, marginBottom: 6 }}>
            正在回复「{replyTarget.content.length > 20 ? replyTarget.content.slice(0, 20) + '...' : replyTarget.content}」
            <span onClick={() => setReplyTarget(null)} style={{ color: '#3c8dff', cursor: 'pointer', marginLeft: 8 }}>取消</span>
          </p>
        )}
        <textarea
          ref={textareaRef}
          placeholder={replyTarget ? '回复这条评论...' : '写下你的回应...'}
          value={replyContent}
          rows={3}
          onChange={(e) => setReplyContent(e.target.value)}
          style={{ width: '100%', padding: '8px 12px' }}
        />
        {msg && <p style={{ color: '#2e8b57' }}>{msg}</p>}
        {error && <p style={{ color: '#e74c3c' }}>{error}</p>}
        <button type="submit" disabled={submitting} style={{ marginTop: 8, padding: '8px 20px' }}>
          {submitting ? '提交中...' : replyTarget ? '回复这条评论' : '回复'}
        </button>
      </form>
    </div>
  )
}
