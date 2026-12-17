import { useEffect, useState } from 'react'
import { getUnread } from './api/user'
import request from './api/request'
import { Outlet, useNavigate, Link, NavLink } from 'react-router-dom'
import { getAuth, clearAuth } from './store/auth'

const ROLE_NAME = { student: '学生', teacher: '老师', admin: '管理员' }

export default function App() {
  const navigate = useNavigate()
  const auth = getAuth()
  const role = auth?.role

  const [unread, setUnread] = useState(0)
  const [supportCount, setSupportCount] = useState(0)
  const [displayName, setDisplayName] = useState(auth?.name)
  useEffect(() => {
    if (role !== 'student') return
    let active = true
    const refresh = () => {
      setDisplayName(getAuth()?.name)
      getUnread().then(r => { if(active) setUnread(r.data.count) }).catch(()=>{})
    }
    refresh()
    const timer = setInterval(refresh, 30000)
    window.addEventListener('profile-update', refresh)
    return () => {
      active = false
      clearInterval(timer)
      window.removeEventListener('profile-update', refresh)
    }
  }, [role, auth?.userId])

  useEffect(() => {
    if (!['student','teacher'].includes(role)) return
    let active=true
    const refresh=()=>request.get('/support/summary').then(r=>{if(active)setSupportCount(r.data.count)}).catch(()=>{})
    refresh()
    const timer=setInterval(refresh,30000)
    window.addEventListener('support-update',refresh)
    return ()=>{active=false;clearInterval(timer);window.removeEventListener('support-update',refresh)}
  },[role,auth?.userId])
  const handleLogout = () => {
    clearAuth()
    navigate('/login')
  }

  // 根据角色显示的导航项
  const navItems = role === 'teacher'
      ? [{ to: '/warning', label: '预警工作台' }, { to: '/support', label: '师生关怀'+(supportCount?' ('+supportCount+')':'') }, { to: '/', label: '社区' }, { to: '/trend', label: '趋势分析' }, { to: '/dashboard', label: '数据看板' }]
    : role === 'admin'
      ? [{ to: '/admin', label: '系统管理' }, { to: '/dashboard', label: '数据看板' }]
      : [{ to: '/', label: '社区' }, { to: '/wellbeing', label: '心灵空间' }, { to: '/support', label: '教师支持'+(supportCount?' ('+supportCount+')':'') }, { to: '/rewards/points', label: '积分商城' }, { to: '/rewards/help', label: '互助称号' }, { to: '/profile', label: '我的' }]

  return (
    <div className="app">
      <header className="app-header">
        <Link to="/" style={{ textDecoration: 'none', color: 'inherit' }} className="app-title">Empathia · 大学生情感互助系统</Link>
        <nav className="app-nav" aria-label="主导航">
          {navItems.map((n) => (
            <NavLink key={n.to} to={n.to} end>{n.label}</NavLink>
          ))}
          {role === 'student' && <Link to="/profile?tab=messages" style={{color:'inherit'}}>消息{unread > 0 ? ' ('+unread+')' : ''}</Link>}
        </nav>
        {auth && (
          <span className="app-user">
            <Link to="/profile" style={{ color: 'inherit' }}>{role === 'student' ? displayName : auth.name}（{ROLE_NAME[role]}）</Link>
            <button onClick={handleLogout}>退出</button>
          </span>
        )}
      </header>
      <main className="app-main">
        <Outlet />
      </main>
    </div>
  )
}
