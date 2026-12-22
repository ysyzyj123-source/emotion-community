import {warmModels} from '../api/post'
import { useEffect, useRef, useState } from 'react'
import { useNavigate, Link, useLocation } from 'react-router-dom'
import { createPost } from '../api/post'
import { getAuth } from '../store/auth'
import { MediaComposer } from '../components/CommunityMedia'
import {intents} from '../components/MutualSupport'

const writingPrompts = [
  ['我只想说说', '最近发生了一件事，我想说说自己的感受。事情是这样的：'],
  ['我想听听建议', '我遇到了一个问题，想听听大家的建议。现在卡住我的地方是：'],
  ['想找有相似经历的人', '有人也经历过类似的事吗？我最近遇到的是：'],
]

export default function CreatePost() {
  useEffect(() => { warmModels('publish') }, [])
  const contentRef = useRef(null)
  const [percent,progress]=useState(0)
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
  const {state}=useLocation()
  const [preview,setPreview]=useState(false)
  const [seeking, setSeeking] = useState(draft.seeking ?? false)
  const [intent,setIntent]=useState(draft.intent||'')
  const chooseIntent=value=>{setIntent(value);setSeeking(['comfort','advice','resonance'].includes(value))}
  const [isPrivate, setPrivate] = useState(draft.isPrivate ?? false)
  const publishLabel = isPrivate ? '保存私密帖子' : '发布'
  const [title, setTitle] = useState(draft.title ?? '')
  const [content, setContent] = useState(draft.content ?? '')
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [media, setMedia] = useState([])
  const [recording, setRecording] = useState(false)

  useEffect(() => {
    if (!result) return
    const timer = setTimeout(() => navigate(`/post/${result.post_id}`), 1500)
    return () => clearTimeout(timer)
  }, [navigate, result])

  useEffect(() => {
    try {
      if (result || (!title && !content && !seeking && !intent)) localStorage.removeItem(key)
      else localStorage.setItem(key, JSON.stringify({ title, content, seeking, intent, isPrivate }))
    } catch { setDraftUnavailable(true) }
  }, [key, title, content, seeking, intent, isPrivate, result])

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (posting.current || recording) return
    setError('')
    if (!title.trim() || (!content.trim() && !media.length)) {
      setError('请填写标题，并添加正文或附件')
      return
    }
    progress(0);posting.current = true
    setLoading(true)
    try {
      const res = await createPost({ title, content, seeking_support: seeking, support_intent:intent||null, is_private:isPrivate, media },e=>{if(e.total)progress(Math.round(100*e.loaded/e.total))})
      try { localStorage.removeItem(key) } catch {}
      setMedia([])
      setResult(res.data)
    } catch (err) {
      posting.current = false
      setLoading(false)
      setError(err?.response?.data?.msg || '发布失败')
    }
  }

  return (
    <div className="compose">
      <Link to={state?.source||'/'}>← 返回社区</Link>
      <header><h2>分享心情</h2>
        <button className="phone-only" form="publish" disabled={loading||recording||!title.trim()||(!content.trim()&&!media.length)}>{result?'已保存':loading?(!percent?'保存中':percent===100?'处理中':percent+'%'):publishLabel}</button><button type="button" aria-pressed={preview} onClick={()=>setPreview(v=>!v)}>{preview?'继续编辑':'预览帖子'}</button></header>
      {preview&&<article className="review"><strong>{getAuth()?.name}</strong><h2>{title||'未填写标题'}</h2><p>{content||'暂无正文'}</p><small>{media.length} 个附件 {seeking?' · 想听听建议':''}</small></article>}
      <form id="publish" onSubmit={handleSubmit}>
        <div hidden={preview}>
        <div style={{ marginBottom: 12 }}>
          <input
            aria-label="标题" placeholder="用一句话概括你的心情"
            value={title}
            maxLength={50}
            onChange={(e) => setTitle(e.target.value)}
            style={{ width: '100%', padding: '8px 12px' }}
          />
        </div>
        <div style={{ marginBottom: 12 }}>
          <div className="writing-count">{title.length} / 50</div>
          <div role="group" aria-label="发帖开头" style={{ marginBottom: 8 }}>
            <p style={{ margin: '0 0 6px' }}>不知道写什么？选一个开头</p>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              {writingPrompts.map(([label, prompt]) => (
                <button key={label} type="button" onClick={() => { insertPrompt(prompt); chooseIntent(label==='我只想说说'?'vent':label==='我想听听建议'?'advice':'resonance') }} disabled={loading}>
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
        </div>
        <MediaComposer media={media} setMedia={setMedia} disabled={loading} onRecording={setRecording} />
        <div role="group" aria-label="互助需求"><strong>此刻希望获得什么？</strong><div className="mutual-options">{Object.entries(intents).map(([value,label])=><button type="button" key={value} aria-pressed={intent===value} disabled={loading} onClick={()=>chooseIntent(intent===value?'':value)}>{label}</button>)}</div></div>
        <label><input type="checkbox" checked={isPrivate} disabled={loading} onChange={e=>setPrivate(e.target.checked)}/> 仅自己可见</label>
        {isPrivate ? <p className="notice">私密帖子只在「我的帖子」显示，保存时不会生成预警。</p> : <p className="notice">以 <strong>{getAuth()?.name}</strong> 发布，社区用户可看到你的账号昵称和帖子内容。触发预警时，教师可在工作台查看相关内容并跟进。</p>}
        <p className="notice">{draftUnavailable ? '本机草稿暂不可用，请在离开前复制正文。' : '草稿保存在此浏览器的当前账号下，共用电脑可手动清除。'}</p>
        <button type="button" disabled={loading || recording || !(title || content || seeking || media.length)}
          onClick={() => { if(!confirm('清除文字和附件？此操作无法撤销。'))return; setTitle(''); setContent(''); chooseIntent(''); setMedia([]); setError('') }}>清除草稿</button>
        {error && <p style={{ color: '#e74c3c' }}>{error}</p>}
        <button type="submit" disabled={loading || recording || !title.trim() || (!content.trim()&&!media.length)} style={{ padding: '8px 20px' }}>
          {result ? '已保存' : loading ? '保存中…' : publishLabel}
        </button>
      </form>

      {result?.is_private && <p role="status">已保存为私密帖子</p>}
      {result && !result.is_private && (
        <div style={{ marginTop: 16, padding: 12, border: '1px solid var(--border)', borderRadius: 6 }}>
          <p>✅ 发布成功！智能分析结果：</p>
          <p>情感：{result.sentiment}　紧急程度：{result.emergency}</p>
          <p>话题：{result.topic_label}　板块：{result.category}</p>
          {result.warning && <p style={{ color: '#d33' }}>⚠️ 已识别为高风险内容，将推送老师跟进</p>}
        </div>
      )}
    </div>
  )
}
