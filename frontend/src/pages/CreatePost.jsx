import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { createPost } from '../api/post'
import { getAuth } from '../store/auth'

const writingPrompts = [
  ['我只想说说', '最近发生了一件事，我想说说自己的感受。事情是这样的：'],
  ['我想听听建议', '我遇到了一个问题，想听听大家的建议。现在卡住我的地方是：'],
  ['想找有相似经历的人', '有人也经历过类似的事吗？我最近遇到的是：'],
]

export default function CreatePost() {
  const contentRef = useRef(null)
  const posting = useRef(false)
  const key = `empathia:post-draft:${getAuth()?.userId}`
  const [draft] = useState(() => {
    try { return JSON.parse(localStorage.getItem(key)) || {} } catch { return {} }
  })
  const [draftUnavailable, setDraftUnavailable] = useState(false)

  function insertPrompt(prompt) {
    setContent(current => current.trim() ? `${current}\n\n${prompt}` : prompt)
    contentRef.current?.focus()
  }

  const navigate = useNavigate()
  const [seeking, setSeeking] = useState(draft.seeking ?? false)
  const [title, setTitle] = useState(draft.title ?? '')
  const [content, setContent] = useState(draft.content ?? '')
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!result) return
    const timer = setTimeout(() => navigate('/'), 1500)
    return () => clearTimeout(timer)
  }, [navigate, result])

  useEffect(() => {
    try {
      if (result || (!title && !content && !seeking)) localStorage.removeItem(key)
      else localStorage.setItem(key, JSON.stringify({ title, content, seeking }))
    } catch { setDraftUnavailable(true) }
  }, [key, title, content, seeking, result])

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (posting.current) return
    setError('')
    if (!title.trim() || !content.trim()) {
      setError('请填写标题和正文')
      return
    }
    posting.current = true
    setLoading(true)
    try {
      const res = await createPost({ title, content, seeking_support: seeking })
      try { localStorage.removeItem(key) } catch {}
      setResult(res.data)
    } catch (err) {
      posting.current = false
      setLoading(false)
      setError(err?.response?.data?.msg || '发布失败')
    }
  }

  return (
    <div>
      <h2>发布帖子</h2>
      <form onSubmit={handleSubmit}>
        <div style={{ marginBottom: 12 }}>
          <input
            placeholder="标题（最长50字）"
            value={title}
            maxLength={50}
            onChange={(e) => setTitle(e.target.value)}
            style={{ width: '100%', padding: '8px 12px' }}
          />
        </div>
        <div style={{ marginBottom: 12 }}>
          <div role="group" aria-label="发帖开头" style={{ marginBottom: 8 }}>
            <p style={{ margin: '0 0 6px' }}>不知道写什么？选一个开头</p>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              {writingPrompts.map(([label, prompt]) => (
                <button key={label} type="button" onClick={() => { insertPrompt(prompt); setSeeking(label !== "我只想说说") }} disabled={loading}>
                  {label}
                </button>
              ))}
            </div>
          </div>
          <textarea
            ref={contentRef}
            placeholder="写下你的倾诉或分享..."
            value={content}
            rows={6}
            onChange={(e) => setContent(e.target.value)}
            style={{ width: '100%', padding: '8px 12px' }}
          />
        </div>
        <label style={{ display: 'block', marginBottom: 12 }}>
          <input type="checkbox" checked={seeking} disabled={loading} onChange={e => setSeeking(e.target.checked)} />
          希望收到建议或回应
        </label>
        <p>发布后，社区用户可看到标题、正文和该帖中的匿名昵称。触发预警时，教师可在工作台查看相关内容并跟进。</p>
        <p>{draftUnavailable ? '本机草稿暂不可用，请在离开前复制正文。' : '草稿保存在此浏览器的当前账号下，共用电脑可手动清除。'}</p>
        <button type="button" disabled={loading || !(title || content || seeking)}
          onClick={() => { setTitle(''); setContent(''); setSeeking(false); setError('') }}>清除草稿</button>
        {error && <p style={{ color: '#e74c3c' }}>{error}</p>}
        <button type="submit" disabled={loading} style={{ padding: '8px 20px' }}>
          {result ? '已发布' : loading ? '发布中...' : '发布'}
        </button>
      </form>

      {result && (
        <div style={{ marginTop: 16, padding: 12, border: '1px solid #eee', borderRadius: 6 }}>
          <p>✅ 发布成功！智能分析结果：</p>
          <p>情感：{result.sentiment}　紧急程度：{result.emergency}</p>
          <p>话题：{result.topic_label}　板块：{result.category}</p>
          {result.warning && <p style={{ color: '#d33' }}>⚠️ 已识别为高风险内容，将推送老师跟进</p>}
        </div>
      )}
    </div>
  )
}
