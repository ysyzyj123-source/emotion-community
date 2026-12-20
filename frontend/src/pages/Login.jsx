import { ThemeControl } from '../ThemeControl'
import {Welcome} from '../Brand'
import { useState } from 'react'
import { useNavigate, useLocation, Link } from 'react-router-dom'
import { login } from '../api/auth'
import { saveAuth } from '../store/auth'
import NicknameFields, {parseName, formatName, validName, NAME_HELP} from '../components/NicknameFields'

const ROLES = [
  { value: 'student', label: '学生' },
  { value: 'teacher', label: '心理辅导老师' },
]

export default function Login() {
  const navigate = useNavigate()
  const location = useLocation()
  const [nickname,setNickname] = useState(() => parseName(location.state?.nickname))
  const [role, setRole] = useState(location.state?.role==='teacher'?'teacher':'student')
  const [account, setAccount] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    if (role === "student" && !validName(nickname)) {
      setError(NAME_HELP)
      return
    }
    const loginAccount = role === "student" ? formatName(nickname) : account
    if (!loginAccount || !password) {
      setError('请输入账号和密码')
      return
    }
    setLoading(true)
    try {
      const loginRole = role === 'student' && loginAccount === '系统的管理' ? 'admin' : role
      const res = await login({ account: loginAccount, password, role: loginRole })
      saveAuth(res.data)
      // 按角色跳转
      if (res.data.role === 'admin') navigate('/admin')
      else if (res.data.role === 'teacher') navigate('/warning')
      else navigate('/')
    } catch (err) {
      setError(err?.response?.data?.msg || '登录失败，请稍后重试')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-page">
      <ThemeControl floating/>
      <Welcome/>
      <div className="auth-card">
        <h2>欢迎回来</h2>
        <div className="role-tabs">
          {ROLES.map((r) => (
            <button
              key={r.value}
              type="button"
              className={role === r.value ? 'active' : ''}
              onClick={() => {setRole(r.value);setError("")}}
            >
              {r.label}
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit}>
          {role === "student" ? <NicknameFields value={nickname} onChange={setNickname}/> : <input placeholder="工号" value={account} onChange={e=>setAccount(e.target.value)} autoComplete="username" required/>}
          <input
            type="password"
            placeholder="密码"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          {error && <p className="error">{error}</p>}
          <button type="submit" disabled={loading}>
            {loading ? '登录中...' : '登录'}
          </button>
        </form>

        {role === 'teacher' && <p className="switch"><Link to="/teacher-application">申请心理老师认证？</Link></p>}
        {role === 'student' && (
          <p className="switch">
            还没有账号？<Link to="/register">立即注册</Link>
          </p>
        )}
      </div>
    </div>
  )
}
