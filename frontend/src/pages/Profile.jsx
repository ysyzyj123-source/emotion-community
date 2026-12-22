import {CheckUpdateButton} from '../components/AppUpdateGate'
import {formatBeijing} from '../time'
import Avatar from '../components/Avatar'
import Badge, {useCounts} from '../Badge'
import request from '../api/request'
import {clearAuth} from '../store/auth'
import './management.css'
import { useEffect, useState } from 'react'
import {notifications} from '../phone'
import {Capacitor} from '@capacitor/core'
import { Link, useSearchParams } from 'react-router-dom'
import { getProfile, getPointRecords, getActivity, markRead, renameProfile } from '../api/user'
import { getAuth, saveAuth } from '../store/auth'
import NicknameFields, {emptyName, parseName, formatName, validName, NAME_HELP} from '../components/NicknameFields'
import TeacherProfile from './TeacherProfile'

const tabs = {posts:'我的帖子', replies:'我的回复', collections:'收藏', messages:'消息', points:'积分明细', following:'关注进展'}
const notify = () => window.dispatchEvent(new Event('profile-update'))

export default function Profile() {
  const {unread,supportCount}=useCounts()
  const [params,setParams] = useSearchParams()
  const tab = Object.hasOwn(tabs,params.get('tab')) ? params.get('tab') : 'posts'
  const page = Math.max(1,parseInt(params.get('page'),10)||1)
  const [profile,setProfile] = useState(null)
  const [nickname,setNickname] = useState(emptyName)
  const [editing,setEditing] = useState(false)
  const [result,setResult] = useState(null)
  const [error,setError] = useState('')
  const [refresh,setRefresh] = useState(0)
  const [saving,setSaving] = useState(false)
  const auth = getAuth()

  useEffect(()=>{
    if(auth?.role !== 'student') return
    let active = true
    setResult(null)
    setError('')
    Promise.all([getProfile(),tab==='points' ? getPointRecords() : getActivity(tab,page)])
      .then(([p,r])=>{
        if (!active) return
        setProfile(p.data)
        setResult(r.data)
      }).catch(()=>{ if(active) setError('加载失败，请重试') })
    return ()=>{ active=false }
  },[tab,page,refresh,auth?.role,tab==='messages'?unread:null])

  async function save(e) {
    e.preventDefault()
    if(saving) return
    if(!validName(nickname)) {setError(NAME_HELP);return}
    setSaving(true)
    setError('')
    try {
      const {data} = await renameProfile(formatName(nickname))
      saveAuth({...auth,user_id:auth.userId,name:data.name})
      setProfile(p=>({...p,name:data.name}))
      setEditing(false)
      notify()
    } catch(e) {
      setError(e.response?.data?.msg || '昵称保存失败')
    } finally { setSaving(false) }
  }

  async function read(id) {
    try {
      await markRead(id ? {id} : {all:true})
      notify()
      setRefresh(n=>n+1)
    } catch { setError('未能更新已读状态') }
  }

  if(auth?.role==='teacher') return <TeacherProfile/>
  if(auth?.role!=='student') return <h2>{auth?.name} · 个人中心</h2>
  return <section className="student-profile">
     {Capacitor.getPlatform()==='android'&&<label><input type="checkbox" defaultChecked={localStorage.getItem('notify-'+auth.userId)==='1'} onChange={async e=>{
        const el=e.target
        el.checked=el.checked&&await notifications(true).catch(()=>false)
        localStorage.setItem('notify-'+auth.userId,el.checked?'1':'0')
      }}/> 应用运行时通知新消息</label>}
    <nav className="phone-links"><Link to="/profile?tab=messages">我的消息<Badge count={unread}/></Link><Link to="/rewards/points">互助成长</Link><Link to="/wellbeing">心灵空间</Link><Link to="/support">教师支持<Badge count={supportCount}/></Link></nav>
    <header>
      <div className="profile-identity"><Avatar appearance={profile?.appearance}/><h2>{profile?.name || '个人中心'}</h2></div>

      <details className="password-change"><summary>修改密码</summary>
        <form onSubmit={async e=>{
          e.preventDefault()
          try{
            await request.put('/user/password',Object.fromEntries(new FormData(e.currentTarget)))
            clearAuth()
            location.assign('/login')
          }catch(err){alert(err.response?.data?.msg||'修改失败')}
        }}>
          <input type="password" name="old" required autoComplete="current-password" placeholder="原密码"/>
          <input type="password" name="new" required maxLength={128} autoComplete="new-password" placeholder="新密码"/>
          <button>保存并重新登录所有设备</button>
        </form>
      </details>
      {profile&&<span>Lv.{profile.level}　{profile.points} 积分</span>}
      <div className="profile-account-actions">
        {profile&&<button type="button" onClick={()=>{setEditing(!editing);setNickname(parseName(profile.name))}}>{editing?'取消':'修改昵称'}</button>}
        <CheckUpdateButton/>
      </div>
    </header>
    {editing && <form onSubmit={save}>
      <p>昵称也是登录名。保存后请用新昵称登录，所有历史帖子和回复也会显示新昵称。</p>
      <NicknameFields label="新昵称" value={nickname} onChange={setNickname}/>
      <button disabled={saving || !validName(nickname)}>保存</button>
    </form>}
    {profile?.warm_replies != null && <p>我的互助贡献 · 温暖回应 {profile.warm_replies} 条，其中 {profile.warm_adopted} 条被采纳
      {profile.warm_replies >= 10 && <strong className="mutual-badge" title="在他人公开帖子中累计 10 条可见友善回应">温暖传递者</strong>}</p>}
    <nav aria-label="个人中心栏目">
      {Object.entries(tabs).map(([key,name])=>
        <button key={key} aria-pressed={tab===key} onClick={()=>setParams({tab:key})}>{name}{key==='messages'&&<Badge count={unread}/>}</button>)}
    </nav>
    {error && <p role="alert">{error} <button onClick={()=>setRefresh(n=>n+1)}>重新加载</button></p>}
    {tab==='posts' && <Link to="/post/new" state={{source:'/profile?tab=posts'}}>写帖子</Link>}
    {!error && !result && <p>加载中…</p>}
    {tab==='messages' && !!result?.items.length && <button onClick={()=>read()}>全部标记已读</button>}
    {result?.items.length===0 && <p>这里暂时没有记录</p>}
    {result?.items.map((r,i)=>tab==='points'
      ? <article key={i}><strong>{r.change>0?'+':''}{r.change}</strong>　{r.remark || r.action}<small>{r.create_time}</small></article>
      : <article key={r.id}>
          {tab==='posts' && r.is_private && <strong>仅自己可见　</strong>}
          {r.adopted && <strong>已采纳　</strong>}
          {tab==='messages' && !r.read && <button onClick={()=>read(r.id)}>标为已读</button>}
          {['support','support_booking'].includes(r.kind) ? <Link to={r.kind==='support_booking'?'/support?tab=appointments':'/support'} onClick={()=>{if(!r.read)read(r.id)}}>{r.title}</Link> : r.kind === 'future_letter' ? <Link to="/wellbeing?tab=letters" onClick={()=>{if(!r.read)read(r.id)}}>{r.title}</Link> : r.post_id ? <Link to={`/post/${r.post_id}${tab === 'messages'
            ? r.kind === 'checkin' ? '#checkin' : r.kind === 'progress' ? '#progress' : r.reply_id ? `#reply-${r.reply_id}` : ''
            : tab === 'replies' ? `#reply-${r.id}` : tab === 'following' ? '#progress' : ''}`} onClick={()=>{if(tab==='messages' && !r.read) read(r.id)}}>{r.title}</Link>
            : <span>{r.title} · 帖子已不可用</span>}
          {tab === 'following' && <>
            <p>{r.seeking_support === true ? '还想听建议' : r.seeking_support === false ? '告一段落' : '普通讨论'}</p>
            <button disabled={saving} onClick={async () => {
              setSaving(true)
              setError('')
              try {
                await request.delete(`/post/${r.post_id}/follow`)
                if (page > 1 && result.items.length === 1) setParams({ tab, page: String(page - 1) })
                else setRefresh(n => n + 1)
              } catch { setError('取消关注失败，请重试') }
              finally { setSaving(false) }
            }}>取消关注</button>
          </>}
          {r.content && <p>{r.content}</p>}
          {tab === 'following' && !r.content && <p>暂无公开进展</p>}
          <small>{formatBeijing(r.time)}{tab==='messages' && (r.read?' · 已读':' · 未读')}</small>
        </article>)}
    {result?.pages>1 && <footer>
      <button disabled={page===1} onClick={()=>setParams({tab,page:String(page-1)})}>上一页</button>
      {page} / {result.pages}
      <button disabled={page>=result.pages} onClick={()=>setParams({tab,page:String(page+1)})}>下一页</button>
    </footer>}
  </section>
}
