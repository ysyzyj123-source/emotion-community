import { ThemeControl } from '../ThemeControl'
import {Welcome} from '../Brand'
import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { registerStudent } from '../api/auth'

import NicknameFields, {emptyName, formatName, validName, NAME_HELP} from "../components/NicknameFields"


export default function Register() {
  const navigate = useNavigate()
  const [nickname, setNickname] = useState(emptyName)
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    if (!validName(nickname) || !password) {
      setError(!validName(nickname) ? NAME_HELP : '请填写密码')
      return
    }
    if (password.length > 128) {
      setError('密码最长 128 位')
      return
    }
    if (password !== confirm) {
      setError('两次输入的密码不一致')
      return
    }
    setLoading(true)
    try {
      await registerStudent({ nickname: formatName(nickname), password })
      navigate('/login', { state: { registered: true, nickname: formatName(nickname) } })
    } catch (err) {
      setError(err?.response?.data?.msg || '注册失败，请稍后重试')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-page">
      <ThemeControl floating/>
      <Welcome/>
      <div className="auth-card">
        <h2>学生注册</h2>
        <form onSubmit={handleSubmit}>
          <p className="notice">昵称用于登录，也会显示在你的帖子和回复中。</p>
          <NicknameFields value={nickname} onChange={setNickname}/>
          <input
            type="password"
            placeholder="密码"
            maxLength={128}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <input
            type="password"
            placeholder="确认密码"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
          />
          {error && <p className="error">{error}</p>}
          <button type="submit" disabled={loading}>
            {loading ? '注册中...' : '注册'}
          </button>
        </form>
        <p className="switch">
          已有账号？<Link to="/login">返回登录</Link>
        </p>
      </div>
    </div>
  )
}
