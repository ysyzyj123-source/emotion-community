import Avatar from '../components/Avatar'
import Badge, {useCounts} from '../Badge'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { getProfile } from '../api/user'
import request from '../api/request'
import { clearAuth, getAuth } from '../store/auth'
import './teacher-profile.css'

const metrics = [
  ['pending_cases', '待处理求助', '/support'],
  ['active_cases', '进行中关怀', '/support'],
  ['pending_bookings', '待确认预约', '/support?tab=appointments'],
  ['responses', '我的专业回复', null],
]
const shortcuts = [
  ['预警工作台', '/warning'], ['师生关怀', '/support'],
  ['咨询预约', '/support?tab=appointments'], ['互助社区', '/'],
  ['趋势分析', '/trend'], ['数据看板', '/dashboard'],
]

export default function TeacherProfile() {
  const {caseCount,bookingCount}=useCounts()
  const navigate = useNavigate()
  const [profile, setProfile] = useState(null)
  const [loadError, setLoadError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const name = profile?.name || getAuth()?.name || '教师'

  useEffect(() => {
    let active = true
    setLoadError(false)
    getProfile().then(r => {
      if (!r.data?.overview) throw new Error('invalid profile')
      if (active) setProfile(r.data)
    }).catch(() => { if (active) setLoadError(true) })
    return () => { active = false }
  }, [attempt])

  async function savePassword(e) {
    e.preventDefault()
    const {old, new: next, confirm} = Object.fromEntries(new FormData(e.currentTarget))
    if (next !== confirm) { setError('两次输入的新密码不一致'); return }
    if (old === next) { setError('新密码不能与原密码相同'); return }
    setSaving(true)
    setError('')
    try {
      const r = await request.put('/user/password', {old, new: next})
      if (r.code !== 0) throw new Error(r.msg)
      clearAuth()
      navigate('/login', {replace:true})
    } catch (err) { setError(err.response?.data?.msg || '密码修改失败，请重试') }
    finally { setSaving(false) }
  }

  return <main className="teacher-profile">
    <h2>个人中心</h2>
    <div className="teacher-profile-grid">
      <section className="teacher-profile-card teacher-identity">
        <Avatar className="teacher-avatar"/>
        <div><h3>{name}</h3><span className="teacher-role">心理辅导老师</span></div>
        <dl><dt>教师账号</dt><dd>{profile?.account || '—'}</dd></dl>
      </section>
      <section className="teacher-profile-card teacher-overview">
        <h3>我的工作概况</h3>
        {loadError && <p role="alert">加载失败 <button onClick={()=>setAttempt(n=>n+1)}>重试</button></p>}
        <div className="teacher-metrics" aria-busy={!profile && !loadError}>
          {metrics.map(([key,label,to]) => {
            const value = <><span>{label}</span><strong>{profile?.overview?.[key] ?? '—'}</strong></>
            return to ? <Link to={to} key={key}>{value}</Link> : <div key={key}>{value}</div>
          })}
        </div>
      </section>
      <section className="teacher-profile-card teacher-shortcuts">
        <h3>常用功能</h3>
        <div>{shortcuts.map(([label,to])=><Link key={to} to={to}>{label}<Badge count={to==="/support"?caseCount:to==="/support?tab=appointments"?bookingCount:0}/><span aria-hidden="true">›</span></Link>)}</div>
      </section>
      <section className="teacher-profile-card teacher-security">
        <h3>账号设置</h3>
        {!editing ? <button className="teacher-setting" onClick={()=>{setEditing(true);setError('')}}>修改密码 <span aria-hidden="true">›</span></button> :
          <form onSubmit={savePassword}>
            <label>原密码<input name="old" type="password" autoComplete="current-password" required maxLength={128}/></label>
            <label>新密码<input name="new" type="password" autoComplete="new-password" required maxLength={128}/></label>
            <label>确认新密码<input name="confirm" type="password" autoComplete="new-password" required maxLength={128}/></label>
            {error && <p role="alert">{error}</p>}
            <div className="teacher-actions"><button type="button" disabled={saving} onClick={()=>setEditing(false)}>取消</button><button type="submit" disabled={saving}>{saving?'保存中…':'保存并重新登录'}</button></div>
          </form>}
      </section>
    </div>
  </main>
}
