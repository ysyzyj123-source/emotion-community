import { useEffect, useState } from 'react'
import {
  getAdminStats, getPointsConfig, listAdminUsers, listAuditPosts,
  updateAdminUserStatus, updateAuditPostStatus,
} from '../api/admin'

const tabButton = (active) => ({
  padding: '8px 16px', border: '1px solid #d9d9d9', borderRadius: 6,
  background: active ? '#4a90d9' : '#fff', color: active ? '#fff' : '#333', cursor: 'pointer',
})

export default function AdminPanel() {
  const [tab, setTab] = useState('users')
  const [users, setUsers] = useState([])
  const [posts, setPosts] = useState([])
  const [rules, setRules] = useState([])
  const [levelStep, setLevelStep] = useState(0)
  const [stats, setStats] = useState({})
  const [message, setMessage] = useState('')

  const load = async () => {
    try {
      const [userRes, postRes, ruleRes, statRes] = await Promise.all([
        listAdminUsers({ page_size: 100 }), listAuditPosts({ page_size: 100 }),
        getPointsConfig(), getAdminStats(),
      ])
      setUsers(userRes.data.items || [])
      setPosts(postRes.data.items || [])
      setRules(ruleRes.data.rules || [])
      setLevelStep(ruleRes.data.level_step || 0)
      setStats(statRes.data || {})
    } catch (err) {
      setMessage(err?.response?.data?.msg || '管理数据加载失败')
    }
  }
  useEffect(() => { load() }, [])

  const toggleUser = async (user) => {
    try {
      await updateAdminUserStatus(user.id, user.status === 1 ? 0 : 1)
      await load()
      setMessage(`用户“${user.nickname}”状态已更新`)
    } catch (err) { setMessage(err?.response?.data?.msg || '用户状态更新失败') }
  }
  const togglePost = async (post) => {
    try {
      await updateAuditPostStatus(post.id, post.status === 1 ? 0 : 1)
      await load()
      setMessage(`帖子“${post.title}”状态已更新`)
    } catch (err) { setMessage(err?.response?.data?.msg || '帖子状态更新失败') }
  }

  const Stat = ({ label, value }) => (
    <div style={{ padding: 14, minWidth: 130, border: '1px solid #eee', borderRadius: 8 }}>
      <b style={{ fontSize: 24, color: '#4a90d9' }}>{value || 0}</b><div style={{ color: '#777' }}>{label}</div>
    </div>
  )

  return <div>
    <h2>系统管理</h2>
    <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', marginBottom: 20 }}>
      <Stat label="学生总数" value={stats.users?.total} />
      <Stat label="禁用学生" value={stats.users?.disabled} />
      <Stat label="帖子总数" value={stats.posts?.total} />
      <Stat label="已下架帖子" value={stats.posts?.hidden} />
      <Stat label="待处理预警" value={stats.warnings?.pending} />
    </div>
    <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
      <button style={tabButton(tab === 'users')} onClick={() => setTab('users')}>用户管理</button>
      <button style={tabButton(tab === 'posts')} onClick={() => setTab('posts')}>帖子审核</button>
      <button style={tabButton(tab === 'points')} onClick={() => setTab('points')}>积分规则</button>
    </div>
    {message && <p style={{ color: '#2e8b57' }}>{message}</p>}
    {tab === 'users' && <table style={{ width: '100%', borderCollapse: 'collapse' }}>
      <thead><tr><th>昵称</th><th>学号</th><th>积分/等级</th><th>注册时间</th><th>状态</th><th>操作</th></tr></thead>
      <tbody>{users.map((user) => <tr key={user.id}>
        <td>{user.nickname}</td><td>{user.student_no || '-'}</td><td>{user.points} / Lv.{user.level}</td>
        <td>{user.create_time || '-'}</td><td>{user.status === 1 ? '正常' : '已禁用'}</td>
        <td><button onClick={() => toggleUser(user)}>{user.status === 1 ? '禁用' : '启用'}</button></td>
      </tr>)}</tbody>
    </table>}
    {tab === 'posts' && <table style={{ width: '100%', borderCollapse: 'collapse' }}>
      <thead><tr><th>标题/摘要</th><th>作者</th><th>板块</th><th>AI 判断</th><th>状态</th><th>操作</th></tr></thead>
      <tbody>{posts.map((post) => <tr key={post.id}>
        <td><b>{post.title}</b><div style={{ color: '#777', maxWidth: 420 }}>{post.content}</div></td>
        <td>{post.author}</td><td>{post.category}</td><td>{post.sentiment || '-'} / {post.emergency || '-'}</td>
        <td>{post.status === 1 ? '展示中' : '已下架'}</td>
        <td><button onClick={() => togglePost(post)}>{post.status === 1 ? '下架' : '恢复'}</button></td>
      </tr>)}</tbody>
    </table>}
    {tab === 'points' && <div>
      <p>每累计 {levelStep} 分提升一级。当前规则由后端统一管理。</p>
      <table style={{ width: 520, borderCollapse: 'collapse' }}><thead><tr><th>行为</th><th>积分</th></tr></thead>
        <tbody>{rules.map((rule) => <tr key={rule.action}><td>{rule.label}</td><td>+{rule.points}</td></tr>)}</tbody>
      </table>
    </div>}
  </div>
}
