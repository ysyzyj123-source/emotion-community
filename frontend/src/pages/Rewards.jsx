import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import request from '../api/request'
import './rewards.css'

const groups = { avatar: '头像', frame: '头像框', bubble: '聊天气泡', font: '字体', title: '称号' }

export function RewardPreview({ item, className = '' }) {
  return <span className={`reward-preview ${item.id} ${className}`}>{item.preview}</span>
}

export function ReplyIdentity({ appearance = {}, name }) {
  const { avatar, frame, title } = appearance
  return <span className="reply-identity">
    {(avatar || frame) && <span aria-hidden="true" className={`reply-avatar ${frame?.id || ''}`}>{avatar?.preview || '◉'}</span>}
    {name}
    {title && <RewardPreview item={title} />}
  </span>
}

export default function Rewards({ currency }) {
  const points = currency === 'points'
  const heading = points ? '积分商城' : '互助称号'
  const unit = points ? '积分' : '次互助认可'
  const [tab, setTab] = useState(points ? 'avatar' : 'title')
  const [ownedOnly, setOwnedOnly] = useState(false)
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const path = `/user/rewards/${currency}`

  async function load(signal) {
    setError('')
    try {
      const response = await request.get(path, { signal })
      setData(response.data)
    } catch (error) {
      if (!signal?.aborted) setError(error.response?.data?.msg || '加载失败，请重试')
    }
  }

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    return () => controller.abort()
  }, [path])

  async function act(item) {
    if (busy) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const url = `${path}/${item.id}`
      const result = item.owned
        ? await request.put(url, { equipped: !item.equipped })
        : await request.post(url)
      setData(result.data)
      setNotice(item.owned ? (item.equipped ? '已取消装备' : '已装备') : `已兑换「${item.name}」`)
      window.dispatchEvent(new Event('profile-update'))
    } catch (error) {
      setError(error.response?.data?.msg || '操作失败，请重试')
    } finally {
      setBusy(false)
    }
  }

  const available = data?.items.filter(item => item.kind === tab && (!ownedOnly || item.owned))
  return <section className={`rewards-page ${points ? '' : 'rewards-help'}`}>
    <nav className="mutual-options" aria-label="互助成长"><Link className="mutual-badge" to="/rewards/points" aria-current={points?'page':undefined}>积分与装扮</Link><Link className="mutual-badge" to="/rewards/help" aria-current={!points?'page':undefined}>互助称号</Link></nav>
    <header className="rewards-header">
      <div><h1>{heading}</h1>
        <p>{points ? '用社区互动获得的积分兑换社区装扮。发帖积分在收到他人的有效回复后结算。' : '把同学给你的认可，兑换成可以展示的称号。'}</p>
      </div>
      {data && <div className="rewards-balance"><span>可用{points ? '积分' : '认可'}</span><strong>{data.balance}</strong>
        {!points && <span>累计收到 {data.earned} 次</span>}
      </div>}
    </header>
    {!points && data && <section className="title-progress"><h3>称号收藏</h3><progress aria-label="已拥有称号" max={Math.max(1,data.items.filter(i=>i.kind==='title').length)} value={data.items.filter(i=>i.kind==='title' && i.owned).length}/><span>已收藏 {data.items.filter(i=>i.kind==='title' && i.owned).length} / {data.items.filter(i=>i.kind==='title').length}</span></section>}
    {points
      ? <nav className="rewards-controls" aria-label="装扮类别">
          {Object.keys(groups).filter(kind => kind !== 'title').map(kind =>
            <button key={kind} onClick={() => setTab(kind)} aria-pressed={tab === kind}>{groups[kind]}</button>)}
        </nav>
      : <p className="rewards-note">楼主标记他人的回复为有帮助时，同一对账号仅记首次认可。<Link to="/?support=waiting">去回应</Link></p>}
    <label className="rewards-filter"><input type="checkbox" checked={ownedOnly}
      onChange={e => setOwnedOnly(e.target.checked)} /> 只看已兑换</label>
    {error && <p role="alert">{error}{!data && <button onClick={() => load()}>重新加载</button>}</p>}
    {notice && <p role="status">{notice}</p>}
    {!error && !data && <p>加载中…</p>}
    {available?.length === 0 && <p>这个类别还没有兑换记录。</p>}
    <div className="reward-grid">
      {available?.map(item => <article key={item.id} className="reward-card">
        <div className="reward-stage"><RewardPreview item={item} /></div>
        <div className="reward-card-info"><h2>{item.name}</h2>
          <span>{item.equipped ? '使用中' : item.owned ? '已拥有' : `${item.cost} ${unit}`}</span></div>
        <button disabled={busy || (!item.owned && data.balance < item.cost)} onClick={() => act(item)}>
          {item.equipped ? '取消装备' : item.owned ? '装备' : data.balance < item.cost ? '余额不足' : '兑换'}
        </button>
      </article>)}
    </div>
  </section>
}
