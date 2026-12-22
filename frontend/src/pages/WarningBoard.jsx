import {ScorePanel} from './ReviewTools'
import {Evolution,SharedEvolution} from '../components/Evolution'
import {formatBeijing} from '../time'
import Badge from '../Badge'
import { useEffect, useState, useRef } from 'react'
import {Link,useSearchParams} from 'react-router-dom'
import request from '../api/request'
import {getAuth} from '../store/auth'
import { listWarnings, warningStats, getWarning, updateWarningStatus, submitFeedback } from '../api/warning'
import './warning-board.css'

const STATUS_TEXT = { pending: '待处理', following: '跟进中', resolved: '已处理' }
const STATUS_COLOR = { pending: '#e6a23c', following: '#4a90d9', resolved: '#2e8b57' }
const EMG_TEXT = { 0: '正常', 1: '关注', 2: '紧急' }
const EMG_COLOR = { 0: '#999', 1: '#e6a23c', 2: '#d33' }
const TREND_MAP = { improved: '讨论更积极', stable: '基本稳定', worsened: '讨论更消极' }
const TREND_COLOR = { improved: '#2e8b57', stable: '#888', worsened: '#d33' }

export default function WarningBoard() {
  const [params]=useSearchParams()
  const [filter, setFilter] = useState(params.get('filter')==='review'?'review':'')
  const [items, setItems] = useState([])
  const [stats, setStats] = useState({})
  const [selected, setSelected] = useState(null)
  const [status, setStatus] = useState('pending')
  const [remark, setRemark] = useState('')
  const [msg, setMsg] = useState('')
  const [inviteText,setInviteText]=useState('你好，如果你愿意，我可以听听你的感受。是否愿意与我私下沟通？')
  const [inviting,setInviting]=useState(false)

  // AI 反馈 state
  const [fb, setFb] = useState({
    sentiment_correct: null, actual_sentiment: '',
    emergency_correct: null, actual_emergency: '',
    topic_correct: null, actual_topic: '',
    remark: '',
  })
  const [fbMsg, setFbMsg] = useState('')

  const [outcome, setOutcome] = useState('')
  const [refreshError, setRefreshError] = useState('')
  const [saving, setSaving] = useState(false)
  const [revision, setRevision] = useState(0)
  const detailRequest = useRef(0)
  const detailRef = useRef(null)
  useEffect(() => {
    let active = true
    let timer
    async function refresh() {
      try {
        const [list, info] = await Promise.all([listWarnings(filter ? {status:filter} : {}), warningStats()])
        if (!active) return
        setItems(list.data.items || [])
        setStats(info.data)
        setRefreshError('')
      } catch {
        if (active) setRefreshError('刷新失败，当前数据可能已过期，30 秒后重试')
      } finally {
        if (active) timer = setTimeout(refresh, 30000)
      }
    }
    refresh()
    return () => { active = false; clearTimeout(timer) }
  }, [filter, revision])

  const openDetail = (id) => {
    if (saving) return
    const request = ++detailRequest.current
    getWarning(id).then((res) => {
      if (detailRequest.current !== request) return
      setOutcome(res.data.review_outcome || '')
      setFbMsg('')
      setFb({ sentiment_correct: null, actual_sentiment: '', emergency_correct: null, actual_emergency: '', topic_correct: null, actual_topic: '', remark: '' })
      setSelected(res.data)
      setStatus(res.data.handling?.status || 'pending')
      setRemark(res.data.history?.length ? '' : (res.data.handling?.handle_remark || ''))
      setMsg('')
    }).catch(() => setMsg("详情加载失败，请重试"))
  }

  useEffect(()=>{
    const id=Number(params.get('case'))
    if(Number.isSafeInteger(id)&&id>0)openDetail(id)
  },[params])

  useEffect(() => {
    const el = detailRef.current
    if (!selected || !el) return
    if (!el.open) el.showModal()
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = previousOverflow
      if (el.open) el.close()
    }
  }, [selected])

  const closeDetail = () => {
    if (saving) return
    detailRequest.current++
    setSelected(null)
  }

  const save = async () => {
    setSaving(true)
    detailRequest.current++
    try {
      await updateWarningStatus(selected.warning_id, { status, handle_remark: remark, review_outcome: outcome })
      setMsg('已保存处理结果')
      setSelected(null)
      setRevision(v => v + 1)
    } catch (err) {
      setMsg(err?.response?.data?.msg || '保存失败')
    } finally {
      setSaving(false)
    }
  }

  const submitFb = async () => {
    if (fb.sentiment_correct === false && !fb.actual_sentiment) { setFbMsg('请选择正确情感标签'); return }
    if (fb.emergency_correct === false && !fb.actual_emergency) { setFbMsg('请选择正确风险等级'); return }
    if (fb.topic_correct === false && !fb.actual_topic) { setFbMsg('请选择正确板块'); return }
    try {
      await submitFeedback(selected.warning_id, fb)
      setFbMsg('已提交 AI 反馈')
      setFb({ sentiment_correct: null, actual_sentiment: '', emergency_correct: null, actual_emergency: '', topic_correct: null, actual_topic: '', remark: '' })
    } catch (err) {
      setFbMsg(err?.response?.data?.msg || '提交失败')
    }
  }

  const Card = ({ label, value, color }) => (
    <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: '12px 20px', textAlign: 'center', minWidth: 100 }}>
      <div style={{ color, fontSize: 24, fontWeight: 700 }}>{value}</div>
      <div style={{ color: 'var(--muted)', fontSize: 13 }}>{label}</div>
    </div>
  )

  return (
    <div>
      <h2>AI 风险工作台</h2>
      <SharedEvolution revision={stats}/>
      <p aria-live="polite">每 30 秒刷新 · {stats.review || 0} 条人工复核尚未完成
        <button onClick={() => setRevision(v => v+1)}>立即刷新</button>
      </p>
      {refreshError && <p role="alert">{refreshError}</p>}
      {!selected && msg && <p role="status">{msg}</p>}

      {/* 顶部统计卡片 */}
      <div style={{ display: 'flex', gap: 16, marginBottom: 20 }}>
        <Card label="今日预警" value={stats.today || 0} color="#4a90d9" />
        <Card label="待处理" value={stats.pending || 0} color="#e6a23c" />
        <Card label="跟进中" value={stats.following || 0} color="#4a90d9" />
        <Card label="已处理" value={stats.resolved || 0} color="#2e8b57" />
      </div>

      {/* 筛选 */}
      <div style={{ marginBottom: 12, display: 'flex', gap: 8 }}>
        {[['', '全部'], ['review', '待人工复核'], ['pending', '待处理'], ['following', '跟进中'], ['resolved', '已处理']].map(([v, label]) => (
          <button key={v} onClick={() => setFilter(v)} style={{ fontWeight: filter === v ? 700 : 400 }}>{label}<Badge count={['review','pending'].includes(v)?stats[v]:0}/></button>
        ))}
      </div>

      {items.length === 0 && <p>暂无预警记录</p>}

      {/* 风险列表 */}
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr style={{ borderBottom: '2px solid #eee', color: 'var(--muted)', fontSize: 13 }}>
            <th style={{ textAlign: 'left', padding: 8 }}>风险等级</th>
            <th style={{ textAlign: 'left', padding: 8 }}>帖子摘要</th>
            <th style={{ textAlign: 'left', padding: 8 }}>主题</th>
            <th style={{ textAlign: 'left', padding: 8 }}>模型置信度</th>
            <th style={{ textAlign: 'left', padding: 8 }}>状态</th>
            <th style={{ textAlign: 'left', padding: 8 }}>时间</th>
          </tr>
        </thead>
        <tbody>
          {items.map((it) => (
            <tr key={it.id} style={{ borderBottom: '1px solid var(--border)', cursor: 'pointer' }}
                onClick={() => openDetail(it.id)}>
              <td style={{ padding: 8, color: it.review_outcome ? ({'正常':'#777','关注':'#a05b00','紧急':'#c22'}[it.review_outcome]) : it.review_reason ? '#965600' : EMG_COLOR[it.emergency_level] || '#999', fontWeight: 600 }}>
                {it.review_outcome ? '人工 · ' + it.review_outcome : it.review_reason ? '需复核' : EMG_TEXT[it.emergency_level] || it.emergency}
              </td>
              <td style={{ padding: 8 }}>{it.reply_id ? '【回复】' : '【原帖】'}{it.content}</td>
              <td style={{ padding: 8 }}>{it.topic_label}</td>
              <td style={{ padding: 8 }}>
                {it.emergency_confidence != null ? `${(it.emergency_confidence * 100).toFixed(0)}%` : '-'}
              </td>
              <td style={{ padding: 8, color: STATUS_COLOR[it.status] }}>{STATUS_TEXT[it.status] || it.status}</td>
              <td style={{ padding: 8, color: 'var(--muted)', fontSize: 12 }}>{it.create_time}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {/* 详情弹窗 */}
      {selected && (
        <dialog ref={detailRef} className="risk-detail-dialog" aria-labelledby="risk-detail-title"
                onCancel={(e) => { e.preventDefault(); closeDetail() }}
                onClick={(e) => { if (e.target === e.currentTarget) closeDetail() }}>
          <div className="risk-detail-shell">
            <div className="risk-detail-head">
              <h3 id="risk-detail-title">风险详情 #{selected.warning_id}（{selected.post?.title}）</h3>
              <button type="button" className="risk-detail-close" aria-label="关闭风险详情" disabled={saving} onClick={closeDetail}>
                <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"/></svg>
              </button>
            </div>
            <div className="risk-detail-body">
              <p style={{ whiteSpace: 'pre-wrap', background: 'var(--soft)', padding: 10, borderRadius: 4 }}>{selected.reply_id && <strong>预警回复 #{selected.reply_id} · {selected.source_content}<br/><br/>原帖背景 · </strong>}{selected.post?.content}</p>

          <div style={{ display: 'flex', gap: 24, margin: '12px 0', flexWrap: 'wrap' }}>
            <div>
              <b>BERT 风险结果</b>
              <p style={{ margin: '4px 0', fontSize: 13 }}>
                情感：{selected.risk?.sentiment}（置信 {selected.risk?.sentiment_confidence != null ? `${(selected.risk.sentiment_confidence * 100).toFixed(0)}%` : '-'}）
              </p>
              <p style={{ margin: '4px 0', fontSize: 13, color: EMG_COLOR[selected.risk?.emergency_level] || '#999' }}>
                紧急：{EMG_TEXT[selected.risk?.emergency_level] || selected.risk?.emergency}（置信 {selected.risk?.emergency_confidence != null ? `${(selected.risk.emergency_confidence * 100).toFixed(0)}%` : '-'}）
              </p>
              <p style={{ margin: '4px 0', fontSize: 13 }}>情感分值：{selected.risk?.valence}</p>
              <p style={{ margin: '4px 0', fontSize: 12, color: 'var(--muted)' }}>模型版本：{selected.risk?.model_version}</p>
            </div>
            <div>
              <b>Topic 结果</b>
              <p style={{ margin: '4px 0', fontSize: 13 }}>板块：{selected.topic?.display_category||selected.topic?.final_category}</p>
              <p style={{ margin: '4px 0', fontSize: 13 }}>得分：{selected.topic?.final_score}</p>
              <p style={{ margin: '4px 0', fontSize: 13 }}>决策来源：{selected.topic?.decision_source}</p>
              <p style={{ margin: '4px 0', fontSize: 12, color: 'var(--muted)' }}>语义：{selected.topic?.semantic_category} | LDA：{selected.topic?.lda_category} | 规则：{selected.topic?.rule_category}</p>
              <p style={{ margin: '4px 0', fontSize: 12, color: 'var(--muted)' }}>模型版本：{selected.topic?.model_version}</p>
            </div>
          </div>

          {/* 讨论氛围变化（动态社区情感） */}
          {selected.post?.id&&<ScorePanel key={selected.post.id} id={selected.post.id} onSaved={()=>openDetail(selected.warning_id)}/>}
          {selected.post?.id&&<Evolution key={selected.post.id} id={selected.post.id} revision={stats}/>}
          {selected.dynamic_sentiment && (
            <div style={{ margin: '12px 0', padding: 12, border: '1px solid var(--border)', borderRadius: 6, background: 'var(--soft)' }}>
              <b>讨论氛围变化</b>
              <div style={{ display: 'flex', gap: 20, marginTop: 8, fontSize: 13, flexWrap: 'wrap' }}>
                <span>原帖表达：{selected.dynamic_sentiment.initial_valence}</span>
                <span>讨论氛围：<b style={{ color: selected.dynamic_sentiment.current_valence >= 0 ? '#2e8b57' : '#e74c3c' }}>{selected.dynamic_sentiment.current_valence}</b></span>
                <span>回复表达：{selected.dynamic_sentiment.comment_valence}</span>
                <span>变化：<b>{selected.dynamic_sentiment.delta > 0 ? `+${selected.dynamic_sentiment.delta.toFixed(2)}` : selected.dynamic_sentiment.delta.toFixed(2)}</b></span>
                <span>趋势：<b style={{ color: TREND_COLOR[selected.dynamic_sentiment.trend] }}>{TREND_MAP[selected.dynamic_sentiment.trend]}</b></span>
              </div>
            </div>
          )}

          {selected.review_reason && <p style={{color:'#965600'}}>需人工复核 · {selected.review_reason}</p>}
          {selected.discussion_evidence?.length > 0 && <details open>
            <summary>互动复核 · 按时间查看</summary>
            {selected.discussion_evidence.map((row,i)=><p key={i}>
              <strong>{row.owner?'楼主':'同学'}{row.flagged?' · 疑似攻击':''}</strong>　{row.time}<br/>{row.content}
            </p>)}
            {selected.owner_progress && <p>楼主最新进展 · {selected.owner_progress}</p>}
          </details>}
          <label>人工判断 <select value={outcome} onChange={e=>setOutcome(e.target.value)}>
            <option value="">尚未判断</option>
            {['正常','关注','紧急'].map(v=><option key={v}>{v}</option>)}
          </select></label>
          {selected.history?.length > 0 && <details>
            <summary>跟进历史（{selected.history.length}）</summary>
            {selected.history.map((h,i)=><p key={i}>{formatBeijing(h.time)} · 教师 #{h.teacher_id} · {STATUS_TEXT[h.status]} · {h.outcome || '未判断'}<br/>{h.remark || '无备注'}</p>)}
          </details>}
          <section className="invite-action" style={{margin:'16px 0',padding:12,border:'1px solid #d9e6e4',borderRadius:8}}>
            <h4>主动关怀邀请</h4>
            <p>先保存本人对该预警的人工复核结果（关注或紧急，状态为跟进中），再重新打开详情发送邀请。邀请不替代紧急预警处置。</p>
            {selected.handling?.status==='following' && ['关注','紧急'].includes(selected.review_outcome) && Number(selected.handling?.handled_by)===Number(getAuth()?.userId) && <>
              <textarea rows={3} maxLength={1000} value={inviteText} onChange={e=>setInviteText(e.target.value)} aria-label="关怀邀请内容" style={{width:'100%'}}/>
              <button disabled={inviting||!inviteText.trim()} onClick={async()=>{
                setInviting(true)
                try{await request.post('/support/invitations/'+selected.warning_id,{introduction:inviteText});setMsg('关怀邀请已发送，等待学生自主选择。');window.dispatchEvent(new Event('support-update'))}
                catch(e){setMsg(e.response?.data?.msg||'发送失败')}finally{setInviting(false)}
              }}>发送关怀邀请</button>
            </>}
            <Link to="/support" style={{marginLeft:10}}>前往师生关怀工作台</Link>
          </section>
          {/* 处理 */}
          <div style={{ borderTop: '1px solid var(--border)', paddingTop: 12, marginTop: 12 }}>
            <div style={{ display: 'flex', gap: 8, marginBottom: 8 }}>
              {['pending', 'following', 'resolved'].map((s) => (
                <button key={s} onClick={() => setStatus(s)}
                        style={{ background: status === s ? STATUS_COLOR[s] : '#f0f0f0',
                                 color: status === s ? '#fff' : '#333', fontWeight: 600 }}>{STATUS_TEXT[s]}</button>
              ))}
            </div>
            <textarea maxLength={4000} placeholder="记录本次跟进，历史备注保留在跟进历史中" rows={3} value={remark}
                      onChange={(e) => setRemark(e.target.value)} style={{ width: '100%', padding: 8 }} />
            {msg && <p style={{ color: '#2e8b57' }}>{msg}</p>}
            <div style={{ marginTop: 8, display: 'flex', gap: 8 }}>
              <button disabled={saving} onClick={save} style={{ background: '#4a90d9', color: '#fff' }}>保存处理结果</button>
              <button disabled={saving} onClick={closeDetail}>关闭</button>
            </div>
          </div>

          {!selected.reply_id && (
          <div style={{ borderTop: '1px solid var(--border)', paddingTop: 12, marginTop: 12 }}>
            <h4 style={{ margin: '0 0 8px' }}>AI 判断反馈</h4>
            <div style={{ display: 'flex', gap: 24, flexWrap: 'wrap' }}>
              {/* 情感 */}
              <div>
                <span style={{ fontSize: 13 }}>情感：<b>{selected.risk?.sentiment}</b></span>
                <div style={{ display: 'flex', gap: 4, marginTop: 4 }}>
                  <button onClick={() => setFb({ ...fb, sentiment_correct: true })} style={fb.sentiment_correct === true ? { background: '#2e8b57', color: '#fff' } : {}}>✓正确</button>
                  <button onClick={() => setFb({ ...fb, sentiment_correct: false })} style={fb.sentiment_correct === false ? { background: '#d33', color: '#fff' } : {}}>✕错误</button>
                </div>
                {fb.sentiment_correct === false && (
                  <select value={fb.actual_sentiment} onChange={(e) => setFb({ ...fb, actual_sentiment: e.target.value })} style={{ marginTop: 4, display: 'block' }}>
                    <option value="">选择正确情感</option>
                    {['负向', '正向', '中性'].map((v) => <option key={v} value={v}>{v}</option>)}
                  </select>
                )}
              </div>
              {/* 风险 */}
              <div>
                <span style={{ fontSize: 13 }}>风险：<b>{selected.risk?.emergency_level === 2 ? '紧急' : selected.risk?.emergency_level === 1 ? '关注' : '正常'}</b></span>
                <div style={{ display: 'flex', gap: 4, marginTop: 4 }}>
                  <button onClick={() => setFb({ ...fb, emergency_correct: true })} style={fb.emergency_correct === true ? { background: '#2e8b57', color: '#fff' } : {}}>✓正确</button>
                  <button onClick={() => setFb({ ...fb, emergency_correct: false })} style={fb.emergency_correct === false ? { background: '#d33', color: '#fff' } : {}}>✕错误</button>
                </div>
                {fb.emergency_correct === false && (
                  <select value={fb.actual_emergency} onChange={(e) => setFb({ ...fb, actual_emergency: e.target.value })} style={{ marginTop: 4, display: 'block' }}>
                    <option value="">选择正确风险</option>
                    {['正常', '关注', '紧急'].map((v) => <option key={v} value={v}>{v}</option>)}
                  </select>
                )}
              </div>
              {/* 板块 */}
              <div>
                <span style={{ fontSize: 13 }}>板块：<b>{selected.topic?.display_category||selected.topic?.final_category || '历史数据'}</b></span>
                <div style={{ display: 'flex', gap: 4, marginTop: 4 }}>
                  <button onClick={() => setFb({ ...fb, topic_correct: true })} style={fb.topic_correct === true ? { background: '#2e8b57', color: '#fff' } : {}}>✓正确</button>
                  <button onClick={() => setFb({ ...fb, topic_correct: false })} style={fb.topic_correct === false ? { background: '#d33', color: '#fff' } : {}}>✕错误</button>
                </div>
                {fb.topic_correct === false && (
                  <select value={fb.actual_topic} onChange={(e) => setFb({ ...fb, actual_topic: e.target.value })} style={{ marginTop: 4, display: 'block' }}>
                    <option value="">选择正确板块</option>
                    {['学业','恋爱','失物招领','家庭','市场','求职','心理','生活','游戏','找搭子','求助','闲聊'].map(label => <option key={label} value={label}>{label}</option>)}
                  </select>
                )}
              </div>
            </div>
            <textarea placeholder="纠错备注（可选）..." rows={2} value={fb.remark}
                      onChange={(e) => setFb({ ...fb, remark: e.target.value })} style={{ width: '100%', padding: 8, marginTop: 8 }} />
            {fbMsg && <p style={{ color: '#2e8b57' }}>{fbMsg}</p>}
            <button onClick={submitFb} style={{ marginTop: 8, background: '#2e8b57', color: '#fff' }}>提交 AI 反馈</button>
          </div>)}
            </div>
          </div>
        </dialog>
      )}
    </div>
  )
}
