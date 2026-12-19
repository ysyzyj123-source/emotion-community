import { useEffect, useRef, useState } from 'react'
import * as echarts from 'echarts'
import { trendRisk, trendTopic, highRiskTopic, trendSummary } from '../api/warning'

const EMG_COLOR = { normal: '#999', attention: '#e6a23c', urgent: '#d33' }

export default function TrendAnalysis() {
  const [days, setDays] = useState(7)
  const [summary, setSummary] = useState({})
  const [highRisk, setHighRisk] = useState([])
  const riskRef = useRef(null)
  const topicRef = useRef(null)
  const riskChart = useRef(null)
  const topicChart = useRef(null)

  useEffect(() => {
    trendSummary(days).then((res) => setSummary(res.data)).catch(() => {})
    highRiskTopic(days).then((res) => setHighRisk(res.data.items || [])).catch(() => {})
    trendRisk(days).then((res) => {
      const items = res.data.items || []
      if (riskChart.current && riskRef.current) {
        riskChart.current.setOption({
          tooltip: { trigger: 'axis' },
          legend: { data: ['normal', 'attention', 'urgent'] },
          xAxis: { type: 'category', data: items.map((i) => i.date) },
          yAxis: { type: 'value' },
          series: ['normal', 'attention', 'urgent'].map((k) => ({
            name: k, type: 'line', smooth: true, data: items.map((i) => i[k]),
            lineStyle: { color: EMG_COLOR[k] }, itemStyle: { color: EMG_COLOR[k] },
          })),
        })
      }
    }).catch(() => {})
    trendTopic(days).then((res) => {
      const items = res.data.items || []
      // Top5 topic
      const byTopic = {}
      items.forEach((i) => { byTopic[i.topic] = byTopic[i.topic] || {}; byTopic[i.topic][i.date] = i.count })
      const topics = Object.keys(byTopic).sort((a, b) => {
        const sa = Object.values(byTopic[a]).reduce((x, y) => x + y, 0)
        const sb = Object.values(byTopic[b]).reduce((x, y) => x + y, 0)
        return sb - sa
      }).slice(0, 5)
      const dates = [...new Set(items.map((i) => i.date))].sort()
      if (topicChart.current && topicRef.current) {
        topicChart.current.setOption({
          tooltip: { trigger: 'axis' },
          legend: { data: topics },
          xAxis: { type: 'category', data: dates },
          yAxis: { type: 'value' },
          series: topics.map((t) => ({
            name: t, type: 'line', smooth: true,
            data: dates.map((d) => (byTopic[t] && byTopic[t][d]) || 0),
          })),
        })
      }
    }).catch(() => {})
  }, [days])

  useEffect(() => {
    if (riskRef.current && !riskChart.current) riskChart.current = echarts.init(riskRef.current)
    if (topicRef.current && !topicChart.current) topicChart.current = echarts.init(topicRef.current)
    return () => { riskChart.current?.dispose(); topicChart.current?.dispose(); riskChart.current = null; topicChart.current = null }
  }, [])

  const Card = ({ label, value, color }) => (
    <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: '12px 20px', textAlign: 'center', minWidth: 110 }}>
      <div style={{ color, fontSize: 24, fontWeight: 700 }}>{value}</div>
      <div style={{ color: 'var(--muted)', fontSize: 13 }}>{label}</div>
    </div>
  )

  return (
    <div>
      <h2>AI 风险分析</h2>
      <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
        {[7, 30].map((d) => (
          <button key={d} onClick={() => setDays(d)} style={{ fontWeight: days === d ? 700 : 400 }}>
            近{d}天
          </button>
        ))}
      </div>

      <div style={{ display: 'flex', gap: 16, marginBottom: 20, flexWrap: 'wrap' }}>
        <Card label={`近${days}天帖子`} value={summary.posts || 0} color="#4a90d9" />
        <Card label="回复分析数" value={summary.replies || 0} color="#417c88" />
        <Card label="人工处理预警数" value={summary.reviewed || 0} color="#417c88" />
        <Card label="关注（含回复）" value={summary.attention || 0} color="#e6a23c" />
        <Card label="紧急（含回复）" value={summary.urgent || 0} color="#d33" />
        <Card label="高风险比例" value={summary.high_risk_rate != null ? `${(summary.high_risk_rate * 100).toFixed(1)}%` : '-'} color="#d33" />
        <div style={{ padding: '12px 16px', border: '1px solid var(--border)', borderRadius: 8 }}>
          <div style={{ fontSize: 13, color: 'var(--muted)' }}>热点主题</div>
          <div style={{ fontWeight: 700 }}>{summary.top_topic || '-'}</div>
          <div style={{ fontSize: 12, color: 'var(--muted)' }}>高风险主题：{summary.top_risk_topic || '-'}</div>
        </div>
      </div>

      <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: 12, marginBottom: 20 }}>
        <h4>近{days}天风险趋势</h4>
        <div className="chart-surface" ref={riskRef} style={{ height: 280 }} />
      </div>

      <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: 12, marginBottom: 20 }}>
        <h4>主要话题趋势（Top5）</h4>
        <div className="chart-surface" ref={topicRef} style={{ height: 280 }} />
      </div>

      <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: 12 }}>
        <h4>高风险主题排行</h4>
        {highRisk.length === 0 && <p style={{ color: 'var(--muted)' }}>暂无数据</p>}
        {highRisk.map((h) => (
          <div key={h.topic} style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 0', borderBottom: '1px solid var(--border)' }}>
            <span style={{ fontWeight: 600 }}>{h.topic}</span>
            <span style={{ color: '#e6a23c' }}>关注 {h.attention}</span>
            <span style={{ color: '#d33' }}>紧急 {h.urgent}</span>
            <span style={{ fontWeight: 700 }}>高风险 {h.high_risk_total}</span>
          </div>
        ))}
      </div>
    </div>
  )
}
