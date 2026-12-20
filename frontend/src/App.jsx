import {notifyUnread} from './phone'
import { ThemeControl } from './ThemeControl'
import {Brand, Icon} from './Brand'
import { useEffect, useState, useRef } from 'react'
import { getUnread, getProfile } from './api/user'
import request from './api/request'
import { Outlet, useNavigate, useLocation, Link, NavLink } from 'react-router-dom'
import { getAuth, clearAuth, saveAuth } from './store/auth'
import AdminAccount from './components/AdminAccount'

const ROLE_NAME = { student: '学生', teacher: '老师', admin: '管理员' }

export default function App() {
  const navigate = useNavigate()
  const location = useLocation()
  const auth = getAuth()
  const role = auth?.role

  const [unread, setUnread] = useState(0)
  const [summary,setSummary] = useState({count:0})
  const supportCount=summary.count
  const previous=useRef(null)
  useEffect(()=>{
    const total=unread+supportCount
    if(previous.current?.id===auth?.userId&&total>(previous.current?.total??Infinity)&&localStorage.getItem('notify-'+auth?.userId)==='1')notifyUnread().catch(()=>{})
    previous.current={id:auth?.userId,total}
  },[unread,supportCount,auth?.userId])
  const [displayName, setDisplayName] = useState(auth?.name)
  useEffect(() => {
    if (role !== 'student') return
    let active = true
    let seq=0
    const refresh = () => {
      const id=++seq
      getProfile().then(r=>{
        if(!active || !r.data?.name) return
        const current=getAuth()
        if(current?.role==='student' && current.userId===auth?.userId){
          saveAuth({...current,user_id:current.userId,name:r.data.name})
          setDisplayName(r.data.name)
        }
      }).catch(()=>{})
      getUnread().then(r => { if(active&&id===seq) setUnread(r.data.count) }).catch(()=>{})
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
    let seq=0
    const refresh=()=>{
      const id=++seq
      request.get('/support/summary').then(r=>{if(active&&id===seq)setSummary(r.data)}).catch(()=>{})
    }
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
      ? [{ to: '/admin', label: '系统管理' }]
      : [{ to: '/', label: '互助社区' }, {to:'/resonance',label:'寻找共鸣'}, { to: '/wellbeing', label: '心灵空间' }, { to: '/support', label: '教师支持'+(supportCount?' ('+supportCount+')':'') }, { to: '/rewards/points', label: '互助成长' }, { to: '/profile', label: '我的' }]

  return (
    <div className={role==="student"?"app student-shell":"app staff-shell"}>
      <header className="app-header">
        <Link to="/" style={{ textDecoration: 'none', color: 'inherit' }} className="app-title"><Brand/></Link>
        {role==='student'&&<Link className="phone-inbox" to="/profile?tab=messages" aria-label={unread>0?'消息，'+unread+'条未读':'消息'}>
          <span className="phone-inbox-icon"><Icon to="/messages"/>{unread>0&&<span className="phone-inbox-badge">{unread>99?'99+':unread}</span>}</span>
          <span>消息</span>
        </Link>}
        <nav className="app-nav" aria-label="主导航">
          {navItems.map((n) => (
            <NavLink key={n.to} to={n.to} end className={({isActive})=>isActive||(n.to==='/rewards/points'&&location.pathname==='/rewards/help')?'active':undefined}>{<Icon to={n.to}/>}{n.label}</NavLink>
          ))}
          {role === 'student' && <Link to="/profile?tab=messages" style={{color:'inherit'}}><Icon/>消息{unread > 0 ? ' ('+unread+')' : ''}</Link>}
        </nav>
        {auth && (
          <span className="app-user">
            {role === 'admin' ? <AdminAccount name={auth.name} onLogout={handleLogout}/> : <Link to="/profile" style={{ color: 'inherit' }}>{role === 'student' ? displayName : auth.name}（{ROLE_NAME[role]}）</Link>}
            <ThemeControl/>{role !== 'admin' && <button onClick={handleLogout}>退出</button>}
          </span>
        )}
      </header>
      {role==='student'&&<nav className="phone-tabs" aria-label="手机导航">
        {[[ '/', '社区'],['/resonance','共鸣'],['/post/new','发布'],['/support','关怀',supportCount],['/profile','我的',unread]].map(([to,title,count])=>
          <NavLink key={to} end to={to} aria-label={title} className={to==='/post/new'?'publish-tab':''}>
            {to==='/post/new'?<strong>＋</strong>:<><Icon to={to}/>{title}</>}
            {count>0&&<sup>{count>99?'99+':count}</sup>}
          </NavLink>)}
      </nav>}
      <main className="app-main">
        <Outlet context={{unread,supportCount,caseCount:summary.cases,bookingCount:summary.bookings}} />
      </main>
    </div>
  )
}
