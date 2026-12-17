import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { listPosts, listCategories, searchPosts } from '../api/post'
import {getAuth} from '../store/auth'

const CAT_LABEL = { 正向: '#2e8b57', 负向: '#e74c3c', 中性: '#888' }
const EMERGENCY_LABEL = { 紧急: '#d33', 关注: '#e6a23c', 正常: '#999' }

export default function PostList() {
  const [params, setParams] = useSearchParams()
  const filter = ['waiting', 'seeking'].includes(params.get('support')) ? params.get('support') : ''
  const [cats, setCats] = useState([])
  const [activeCat, setActiveCat] = useState(0) // 0=全部
  const [posts, setPosts] = useState([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    listCategories().then((res) => setCats(res.data)).catch(() => {})
  }, [])

  const [draft, setDraft] = useState('')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const [pages, setPages] = useState(0)
  const [mode, setMode] = useState('')
  const [failed, setFailed] = useState(false)
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    let active = true
    setLoading(true)
    setFailed(false)
    setPosts([])
    setMode('')
    const params = { page, support:filter || undefined, category_id: activeCat || undefined }
    const task = query ? searchPosts({...params, q:query, page_size:20}) : listPosts({...params, per_page:20})
    task.then(({data}) => {
      if (!active) return
      setPosts(data.items || [])
      setPages(data.pages || 0)
      setMode(data.mode || '')
    }).catch(() => { if (active) setFailed(true) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [activeCat, query, page, retry, filter])

  return (
    <div>
      <form onSubmit={e=>{e.preventDefault(); setQuery(draft.trim()); setPage(1); setRetry(v=>v+1)}}
            style={{display:'flex',gap:8,marginBottom:16}}>
        <input type="search" value={draft} onChange={e=>setDraft(e.target.value)} maxLength={100}
               style={{flex:1,padding:10,minWidth:0}} aria-label="搜索帖子" placeholder="搜索话题、关键词或描述你的困扰"/>
        <button type="submit">搜索</button>
        {query && <button type="button" onClick={()=>{setQuery('');setDraft('');setPage(1)}}>清除</button>}
      </form>
      <nav aria-label="回应状态" style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
        {[['', '全部帖子'], ['waiting', '还没人回应'], ['seeking', '还想听建议']].map(([value, label]) =>
          <button key={value} aria-pressed={filter === value}
            onClick={() => { setPage(1); setParams(value ? { support: value } : {}) }}>{label}</button>)}
      </nav>
      {mode && <p role="status">“{query}” · {mode === 'keyword' ? '关键词匹配' : '智能搜索 · 最多展示前 100 条'}</p>}
      <div style={{ marginBottom: 16, display: 'flex', flexWrap:'wrap', alignItems: 'center', gap: 8 }}>
        <button
          onClick={() => {setPage(1);setActiveCat(0)}}
          style={{ padding: '6px 14px', fontWeight: activeCat === 0 ? 700 : 400 }}
        >全部</button>
        {cats.map((c) => (
          <button
            key={c.id}
            onClick={() => {setPage(1);setActiveCat(c.id)}}
            style={{ padding: '6px 14px', fontWeight: activeCat === c.id ? 700 : 400 }}
          >{c.name}</button>
        ))}
        {getAuth()?.role === 'student' && <Link to="/post/new" style={{ marginLeft: 'auto', padding: '6px 14px', background: '#4a90d9', color: '#fff', textDecoration: 'none', borderRadius: 4 }}>发帖</Link>}
      </div>

      {loading && <p>加载中...</p>}
      {failed && <p role="alert">加载失败 <button onClick={()=>setRetry(v=>v+1)}>重试</button></p>}
      {!loading && !failed && posts.length === 0 && <p>{query ? '没有匹配的帖子，试试其他关键词或板块' : '暂无帖子'}</p>}

      {posts.map((p) => (
        <div key={p.post_id} style={{ border: '1px solid #eee', padding: 14, marginBottom: 12, borderRadius: 6 }}>
          <Link to={`/post/${p.post_id}`} style={{ textDecoration: 'none', color: '#333' }}>
            <h3 style={{ margin: '0 0 8px' }}>{p.title || p.content.slice(0,30)}</h3>
            <small>{p.supporters ? p.supporters+" 人参与 · "+p.responses+" 条他人回复" : "还没人回应"}
              {p.seeking_support === true && " · 还想听建议"}</small>
          </Link>
          <p style={{ color: '#666', margin: '0 0 8px' }}>{p.content}</p>
          <div style={{ display: 'flex', gap: 12, fontSize: 13, color: '#888', flexWrap: 'wrap' }}>
            <span style={{ color: CAT_LABEL[p.sentiment] || '#888' }}>情感：{p.sentiment}</span>
            <span style={{ color: EMERGENCY_LABEL[p.emergency] || '#888' }}>紧急：{p.emergency}</span>
            <span style={{ fontWeight: 600, color: p.emotion_value >= 0 ? '#2e8b57' : '#e74c3c' }}>情感值：{p.emotion_value}</span>
            {p.tags && <span style={{ color: '#3c8dff' }}>{p.tags}</span>}
            <span>{p.create_time}</span>
          </div>
        </div>
      ))}
      {!loading && !failed && pages > 1 && <nav aria-label="帖子分页">
        <button disabled={page<=1} onClick={()=>setPage(page-1)}>上一页</button>
        <span> {page} / {pages} </span>
        <button disabled={page>=pages} onClick={()=>setPage(page+1)}>下一页</button>
      </nav>}
    </div>
  )
}
