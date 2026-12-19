import { useEffect, useState } from 'react'

export default function Breathing() {
  const [elapsed, setElapsed] = useState(null)
  const running = elapsed !== null && elapsed < 60
  useEffect(() => {
    if (!running) return
    const start = Date.now() - elapsed * 1000
    const timer = setInterval(() => setElapsed(Math.min(60, Math.floor((Date.now() - start) / 1000))), 250)
    return () => clearInterval(timer)
  }, [running])
  const inhale = running && elapsed % 10 < 4
  return <section className="well-card breathing">
    <div><h3>放松片刻</h3><p>跟随舒适的节奏慢慢呼吸，随时可以停止。</p>
      <button type="button" onClick={() => setElapsed(running ? null : 0)}>{running ? '停止练习' : '开始 1 分钟呼吸练习'}</button>
    </div>
    <div className="breathing-visual">
      <div className={'breath-orb '+(running ? (inhale ? 'inhale' : 'exhale') : '')} aria-hidden="true"/>
      <span aria-live="polite">{running ? (inhale ? '慢慢吸气' : '缓缓呼气') : elapsed === 60 ? '练习完成' : '准备好了吗？'}</span>
      {running && <small>{60-elapsed} 秒剩余</small>}
    </div>
  </section>
}
