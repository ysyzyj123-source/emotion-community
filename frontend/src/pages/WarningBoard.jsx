import { useEffect, useState } from 'react'
import { listWarnings, warningStats, getWarning, updateWarningStatus, submitFeedback } from '../api/warning'

const STATUS_TEXT = { pending: '待处理', following: '跟进中', resolved: '已处理' }
const STATUS_COLOR = { pending: '#e6a23c', following: '#4a90d9', resolved: '#2e8b57' }
const EMG_TEXT = { 0: '正常', 1: '关注', 2: '紧急' }
const EMG_COLOR = { 0: '#999', 1: '#e6a23c', 2: '#d33' }
const TREND_MAP = { improved: '情绪改善', stable: '基本稳定', worsened: '情绪恶化' }
const TREND_COLOR = { improved: '#2e8b57', stable: '#888', worsened: '#d33' }

export default function WarningBoard() {
  const [filter, setFilter] = useState('')
  const [items, setItems] = useState([])
  const [stats, setStats] = useState({})
  const [selected, setSelected] = useState(null)
  const [status, setStatus] = useState('pending')
  const [remark, setRemark] = useState('')
  const [msg, setMsg] = useState('')

  // AI 反馈 state
  const [fb, setFb] = useState({
    sentiment_correct: null, actual_sentiment: '',
    emergency_correct: null, actual_emergency: '',
    topic_correct: null, actual_topic: '',
    remark: '',
  })
  const [fbMsg, setFbMsg] = useState('')

  const load = () => {
    const params = filter ? { status: filter } : {}
    listWarnings(params).then((res) => setItems(res.data.items || [])).catch(() => {})
    warningStats().then((res) => setStats(res.data)).catch(() => {})
  }
  useEffect(() => { load() }, [filter])

  const openDetail = (id) => {
    getWarning(id).then((res) => {
      setSelected(res.data)
      setStatus(res.data.handling?.status || 'pending')
      setRemark(res.data.handling?.handle_remark || '')
      setMsg('')
    }).catch(() => {})
  }

  const save = async () => {
    try {
      await updateWarningStatus(selected.warning_id, { status, handle_remark: remark })
      setMsg('已保存处理结果')
      setSelected(null)
      load()
    } catch (err) {
      setMsg(err?.response?.data?.msg || '保存失败')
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
    <div style={{ border: '1px solid #eee', borderRadius: 8, padding: '12px 20px', textAlign: 'center', minWidth: 100 }}>
      <div style={{ color, fontSize: 24, fontWeight: 700 }}>{value}</div>
      <div style={{ color: '#888', fontSize: 13 }}>{label}</div>
    </div>
  )

  return (
    <div>
      <h2>AI 风险工作台</h2>

      {/* 顶部统计卡片 */}
      <div style={{ display: 'flex', gap: 16, marginBottom: 20 }}>
        <Card label="今日预警" value={stats.today || 0} color="#4a90d9" />
        <Card label="待处理" value={stats.pending || 0} color="#e6a23c" />
        <Card label="跟进中" value={stats.following || 0} color="#4a90d9" />
        <Card label="已处理" value={stats.resolved || 0} color="#2e8b57" />
      </div>

      {/* 筛选 */}
      <div style={{ marginBottom: 12, display: 'flex', gap: 8 }}>
        {[['', '全部'], ['pending', '待处理'], ['following', '跟进中'], ['resolved', '已处理']].map(([v, label]) => (
          <button key={v} onClick={() => setFilter(v)} style={{ fontWeight: filter === v ? 700 : 400 }}>{label}</button>
        ))}
      </div>

      {items.length === 0 && <p>暂无预警记录</p>}

      {/* 风险列表 */}
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr style={{ borderBottom: '2px solid #eee', color: '#666', fontSize: 13 }}>
            <th style={{ textAlign: 'left', padding: 8 }}>风险等级</th>
            <th style={{ textAlign: 'left', padding: 8 }}>帖子摘要</th>
            <th style={{ textAlign: 'left', padding: 8 }}>主题</th>
            <th style={{ textAlign: 'left', padding: 8 }}>置信度</th>
            <th style={{ textAlign: 'left', padding: 8 }}>状态</th>
            <th style={{ textAlign: 'left', padding: 8 }}>时间</th>
          </tr>
        </thead>
        <tbody>
          {items.map((it) => (
            <tr key={it.id} style={{ borderBottom: '1px solid #f0f0f0', cursor: 'pointer' }}
                onClick={() => openDetail(it.id)}>
              <td style={{ padding: 8, color: EMG_COLOR[it.emergency_level] || '#999', fontWeight: 600 }}>
                {EMG_TEXT[it.emergency_level] || it.sentiment}
              </td>
              <td style={{ padding: 8 }}>{it.content}</td>
              <td style={{ padding: 8 }}>{it.topic_label}</td>
              <td style={{ padding: 8 }}>
                {it.emergency_confidence != null ? `${(it.emergency_confidence * 100).toFixed(0)}%` : '-'}
              </td>
              <td style={{ padding: 8, color: STATUS_COLOR[it.status] }}>{STATUS_TEXT[it.status] || it.status}</td>
              <td style={{ padding: 8, color: '#999', fontSize: 12 }}>{it.create_time}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {/* 详情 */}
      {selected && (
        <div style={{ marginTop: 20, padding: 16, border: '1px solid #4a90d9', borderRadius: 6 }}>
          <h3>风险详情 #{selected.warning_id}（{selected.post?.title}）</h3>
          <p style={{ whiteSpace: 'pre-wrap', background: '#fafafa', padding: 10, borderRadius: 4 }}>{selected.post?.content}</p>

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
              <p style={{ margin: '4px 0', fontSize: 12, color: '#888' }}>模型版本：{selected.risk?.model_version}</p>
            </div>
            <div>
              <b>Topic 结果</b>
              <p style={{ margin: '4px 0', fontSize: 13 }}>板块：{selected.topic?.final_category}</p>
              <p style={{ margin: '4px 0', fontSize: 13 }}>得分：{selected.topic?.final_score}</p>
              <p style={{ margin: '4px 0', fontSize: 13 }}>决策来源：{selected.topic?.decision_source}</p>
              <p style={{ margin: '4px 0', fontSize: 12, color: '#888' }}>语义：{selected.topic?.semantic_category} | LDA：{selected.topic?.lda_category} | 规则：{selected.topic?.rule_category}</p>
              <p style={{ margin: '4px 0', fontSize: 12, color: '#888' }}>模型版本：{selected.topic?.model_version}</p>
            </div>
          </div>

          {/* 社区情绪演化（动态社区情感） */}
          {selected.dynamic_sentiment && (
            <div style={{ margin: '12px 0', padding: 12, border: '1px solid #e0e0e0', borderRadius: 6, background: '#fafafa' }}>
              <b>社区情绪演化</b>
              <div style={{ display: 'flex', gap: 20, marginTop: 8, fontSize: 13, flexWrap: 'wrap' }}>
                <span>初始情绪：{selected.dynamic_sentiment.initial_valence}</span>
                <span>当前情绪：<b style={{ color: selected.dynamic_sentiment.current_valence >= 0 ? '#2e8b57' : '#e74c3c' }}>{selected.dynamic_sentiment.current_valence}</b></span>
                <span>评论情绪：{selected.dynamic_sentiment.comment_valence}</span>
                <span>变化：<b>{selected.dynamic_sentiment.delta > 0 ? `+${selected.dynamic_sentiment.delta.toFixed(2)}` : selected.dynamic_sentiment.delta.toFixed(2)}</b></span>
                <span>趋势：<b style={{ color: TREND_COLOR[selected.dynamic_sentiment.trend] }}>{TREND_MAP[selected.dynamic_sentiment.trend]}</b></span>
              </div>
            </div>
          )}

          {/* 处理 */}
          <div style={{ borderTop: '1px solid #eee', paddingTop: 12, marginTop: 12 }}>
            <div style={{ display: 'flex', gap: 8, marginBottom: 8 }}>
              {['pending', 'following', 'resolved'].map((s) => (
                <button key={s} onClick={() => setStatus(s)}
                        style={{ background: status === s ? STATUS_COLOR[s] : '#f0f0f0',
                                 color: status === s ? '#fff' : '#333', fontWeight: 600 }}>{STATUS_TEXT[s]}</button>
              ))}
            </div>
            <textarea placeholder="处理备注..." rows={3} value={remark}
                      onChange={(e) => setRemark(e.target.value)} style={{ width: '100%', padding: 8 }} />
            {msg && <p style={{ color: '#2e8b57' }}>{msg}</p>}
            <div style={{ marginTop: 8, display: 'flex', gap: 8 }}>
              <button onClick={save} style={{ background: '#4a90d9', color: '#fff' }}>保存处理结果</button>
              <button onClick={() => setSelected(null)}>关闭</button>
            </div>
          </div>

          {/* AI 判断反馈（模型纠错） */}
          <div style={{ borderTop: '1px solid #eee', paddingTop: 12, marginTop: 12 }}>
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
                <span style={{ fontSize: 13 }}>板块：<b>{selected.topic?.final_category || '历史数据'}</b></span>
                <div style={{ display: 'flex', gap: 4, marginTop: 4 }}>
                  <button onClick={() => setFb({ ...fb, topic_correct: true })} style={fb.topic_correct === true ? { background: '#2e8b57', color: '#fff' } : {}}>✓正确</button>
                  <button onClick={() => setFb({ ...fb, topic_correct: false })} style={fb.topic_correct === false ? { background: '#d33', color: '#fff' } : {}}>✕错误</button>
                </div>
                {fb.topic_correct === false && (
                  <select value={fb.actual_topic} onChange={(e) => setFb({ ...fb, actual_topic: e.target.value })} style={{ marginTop: 4, display: 'block' }}>
                    <option value="">选择正确板块</option>
                    {['学业', '恋爱', '求职', '游戏', '家庭', '心理', '求助', '找搭子', '失物招领', '市场', '闲聊', '生活'].map((v) => <option key={v} value={v}>{v}</option>)}
                  </select>
                )}
              </div>
            </div>
            <textarea placeholder="纠错备注（可选）..." rows={2} value={fb.remark}
                      onChange={(e) => setFb({ ...fb, remark: e.target.value })} style={{ width: '100%', padding: 8, marginTop: 8 }} />
            {fbMsg && <p style={{ color: '#2e8b57' }}>{fbMsg}</p>}
            <button onClick={submitFb} style={{ marginTop: 8, background: '#2e8b57', color: '#fff' }}>提交 AI 反馈</button>
          </div>
        </div>
      )}
    </div>
  )
}
