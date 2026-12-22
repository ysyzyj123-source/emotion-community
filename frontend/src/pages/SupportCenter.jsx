import {formatBeijing} from '../time'
import Badge, {useCounts} from '../Badge'
import {useEffect,useRef,useState} from 'react'
import {Link,useSearchParams} from 'react-router-dom'
import request from '../api/request'
import {getAuth} from '../store/auth'
import './support.css'
import {Desk,Calendar,Timeline} from './CareDesk'
import {day,messageSender} from './care'

const CASE_STATUS={pending:'等待回应',active:'沟通中',closed:'已结束',declined:'已婉拒',cancelled:'已撤回'}
const BOOK_STATUS={pending:'待老师确认',confirmed:'已确认',declined:'未接受',cancelled:'已取消',completed:'已完成'}
const fmt=formatBeijing
const api=(path)=>'/support/'+path
const errorText=e=>e.response?.data?.msg||'操作失败，请重试'
const refreshNav=()=>window.dispatchEvent(new Event('support-update'))
const DEFAULT_INVITE='你好，如果你愿意，我可以听听你的感受。是否愿意与我私下沟通？'

function Action({label,action,busy,onAction,confirmText}) {
  return <button disabled={busy} onClick={()=>{if(!confirmText||confirm(confirmText))onAction(action)}}>{label}</button>
}

export default function SupportCenter(){
  const {caseCount,bookingCount}=useCounts()
  const auth=getAuth()
  const isTeacher=auth?.role==='teacher'
  const [params,setParams]=useSearchParams()
  const tab=params.get('tab')==='appointments'?'appointments':'cases'
  const selected=Number(params.get('case')||0)
  const inviteId=isTeacher?Number(params.get('invite')||0):0
  const [date,choose]=useState('')
  const [cases,setCases]=useState([])
  const [teachers,setTeachers]=useState([])
  const [slots,setSlots]=useState([])
  const [bookings,setBookings]=useState([])
  const [detail,setDetail]=useState(null)
  const [loading,setLoading]=useState(true)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [notice,setNotice]=useState('')
  const [message,setMessage]=useState('')
  const [note,setNote]=useState('')
  const [revision,setRevision]=useState(0)
  const [filters,setFilters]=useState('all')
  const [slotId,setSlotId]=useState('')
  const [teacherId,setTeacherId]=useState('')
  const [rating,setRating]=useState(5)
  const [inviteWarning,setInviteWarning]=useState(null)
  const [inviteText,setInviteText]=useState(DEFAULT_INVITE)
  const [inviteError,setInviteError]=useState('')
  const [inviteBusy,setInviteBusy]=useState(false)
  const chatEnd=useRef(null)
  const actionLock=useRef(false)
  const activeCase=detail?.id===selected?detail:null
  const activeTeacher=!isTeacher&&teachers.find(t=>String(t.id)===teacherId)
  const inviteCase=inviteId?cases.find(c=>c.warning_id===inviteId):null
  const inviteEligible=!!inviteWarning&&inviteWarning.handling?.status==='following'&&
    ['关注','紧急'].includes(inviteWarning.review_outcome)&&
    Number(inviteWarning.handling?.handled_by)===Number(auth?.userId)
  const update=()=>{setRevision(v=>v+1);refreshNav()}

  useEffect(()=>{
    let alive=true, timer
    async function load(){
      try {
        if(isTeacher){
          const [c,b,s]=await Promise.all(['cases','bookings','slots'].map(k=>request.get(api(k))))
          if(!alive)return
          setCases(c.data.items);setBookings(b.data.items);setSlots(s.data.items)
        }else if(tab==='cases'){
          const [c,t]=await Promise.all([request.get(api('cases')),isTeacher?Promise.resolve(null):request.get(api('teachers'))])
          if(!alive)return
          setCases(c.data.items)
          if(t)setTeachers(t.data.items)
        }else{
          const [s,b]=await Promise.all([request.get(api('slots')),request.get(api('bookings'))])
          if(alive){setSlots(s.data.items);setBookings(b.data.items)}
        }
        if(alive)setLoading(false)
      }catch(e){if(alive){setError(errorText(e));setLoading(false)}}
      finally{if(alive)timer=setTimeout(load,10000)}
    }
    setLoading(true);setError('')
    load()
    return()=>{alive=false;clearTimeout(timer)}
  },[tab,revision,isTeacher])

  useEffect(()=>{
    if(!isTeacher||!inviteId){setInviteWarning(null);setInviteError('');return}
    let alive=true
    setInviteWarning(null);setInviteError('');setInviteText(DEFAULT_INVITE)
    request.get('/warning/'+inviteId).then(r=>{if(alive)setInviteWarning(r.data)})
      .catch(e=>{if(alive)setInviteError(errorText(e))})
    return()=>{alive=false}
  },[isTeacher,inviteId])
  useEffect(()=>{
    if(isTeacher&&inviteId&&inviteCase)setParams({tab:'cases',case:String(inviteCase.id)})
  },[isTeacher,inviteId,inviteCase,setParams])

  useEffect(()=>{setMessage('');setDetail(null)},[selected,tab])
  useEffect(()=>{
    let alive=true,timer
    if(tab!=='cases'||!selected){return}
    async function load(){
      try{
        // Mark before reading so messages arriving during the read remain flagged.
        await request.put(api('cases/'+selected+'/read'))
        const r=await request.get(api('cases/'+selected))
        if(!alive)return
        setDetail(r.data)
        setCases(rows=>rows.map(c=>c.id===r.data.id?{...c,...r.data}:c))
        refreshNav()
      }catch(e){if(alive){setError(errorText(e))}}
      finally{if(alive)timer=setTimeout(load,5000)}
    }
    load()
    return()=>{alive=false;clearTimeout(timer)}
  },[selected,tab,revision])
  useEffect(()=>{setNote(detail?.teacher_note||'')},[detail?.id,detail?.teacher_note])
  const follow=useRef(true)
  useEffect(()=>{follow.current=true},[selected])
  useEffect(()=>{
    const box=chatEnd.current?.parentElement
    if(box&&follow.current)box.scrollTop=box.scrollHeight
  },[activeCase?.id,activeCase?.messages?.length])

  async function act(fn,success='操作成功'){
    if(actionLock.current)return
    actionLock.current=true;setBusy(true);setError('');setNotice('')
    try {await fn();setNotice(success);update()}
    catch(e){setError(errorText(e))}
    finally{actionLock.current=false;setBusy(false)}
  }
  const switchTab=t=>{setNotice('');setError('');setParams({tab:t})}
  const openCase=id=>{setFilters('all');setNotice('');setParams({tab:'cases',case:String(id)})}
  const caseAction=action=>act(()=>request.put(api('cases/'+selected+'/status'),{action}),
    action==='accept' ? (isTeacher?'已接受，可以开始对话了':'已接受师生关怀，现在可以和老师对话了')
      : action==='decline' ? '已婉拒' : action==='close' ? '本次求助已结束' : '操作成功')
  async function sendInvite(){
    if(inviteBusy||!inviteText.trim())return
    setInviteBusy(true);setInviteError('');setNotice('')
    try{
      const r=await request.post(api('invitations/'+inviteId),{introduction:inviteText.trim()})
      setInviteText(DEFAULT_INVITE)
      setParams({tab:'cases',case:String(r.data.id)})
      setRevision(v=>v+1)
      refreshNav()
      setNotice('关怀邀请已发送，等待帖主选择是否接受；接受后即可在师生关怀中对话。')
    }catch(e){setInviteError(errorText(e))}
    finally{setInviteBusy(false)}
  }
  const bookingAction=(id,action)=>act(()=>request.put(api('bookings/'+id+'/status'),{action}))
  const recipient=activeCase&&(activeCase.origin==='request'?isTeacher:!isTeacher)
  const matches=r=>!isTeacher||!date||day(r.starts_at)===date
  const shownSlots=slots.filter(matches),shownBookings=bookings.filter(matches)
  const visibleCases=cases.filter(c=>filters==='all'||c.status===filters)

  return <section className="support-page">
    <header className="support-header"><div><h2>{isTeacher?'师生关怀工作台':'教师支持'}</h2><p>{isTeacher?'处理求助、关怀会话和咨询预约。':'主动寻求老师的支持，选择适合自己的沟通方式。'}</p></div>{isTeacher&&<Link to="/warning">返回预警工作台</Link>}</header>
    {isTeacher&&inviteId>0&&!inviteCase&&<section className="support-card support-invite-card">
      <h3>发送关怀邀请</h3>
      {inviteError&&<p role="alert" className="support-error">{inviteError}</p>}
      {!inviteWarning&&!inviteError&&<p>正在读取预警信息…</p>}
      {inviteWarning&&<>
        <p className="support-text">关联预警：<b>{inviteWarning.post?.title||'（无标题）'}</b></p>
        {inviteEligible?<>
          <p>给帖主发送一条关怀邀请消息；对方选择接受后，你们可以在师生关怀中继续对话。邀请不替代紧急预警处置。</p>
          <textarea rows={4} maxLength={1000} value={inviteText} onChange={e=>setInviteText(e.target.value)} aria-label="关怀邀请消息" placeholder="输入想对帖主说的话…"/>
          <div className="support-actions">
            <button disabled={inviteBusy||!inviteText.trim()} onClick={sendInvite}>{inviteBusy?'发送中…':'发送关怀邀请'}</button>
            <button disabled={inviteBusy} onClick={()=>setParams({tab:'cases'})}>暂不发送</button>
          </div>
        </>:<>
          <p role="alert">发送关怀邀请前，请先把该预警的人工判断设为“关注”或“紧急”，并将处理状态保存为“跟进中”。</p>
          <div className="support-actions">
            <Link to={'/warning?case='+inviteId}>返回预警详情</Link>
            <button onClick={()=>setParams({tab:'cases'})}>暂不发送</button>
          </div>
        </>}
      </>}
      {inviteError&&inviteWarning&&<div className="support-actions"><button onClick={()=>setParams({tab:'cases'})}>暂不发送</button></div>}
    </section>}
    {isTeacher&&!loading&&!error&&<Desk cases={cases} bookings={bookings} open={openCase} appointments={()=>{choose('');switchTab('appointments')}}/>}
    <nav className="support-tabs"><button aria-pressed={tab==='cases'} onClick={()=>switchTab('cases')}>{isTeacher?'求助与关怀':'我的求助'}<Badge count={caseCount??cases.filter(c=>c.unread).length}/></button><button aria-pressed={tab==='appointments'} onClick={()=>switchTab('appointments')}>咨询预约<Badge count={bookingCount}/></button></nav>
    {error&&<p role="alert" className="support-error">{error} <button onClick={update}>重试</button></p>}
    {notice&&<p role="status">{notice}</p>}
    {loading&&<p>正在加载…</p>}
    {!isTeacher&&<p className="support-privacy">会话仅你与指定老师可以查看；教师不会因此获得你的私人树洞或日历。平台不是实时紧急救助渠道，如果你现在面临危险，请联系身边可信赖的人或当地紧急救援服务。</p>}
    {tab==='cases'&&<>
      {!isTeacher&&<section className="support-card"><h3>主动求助</h3><form onSubmit={e=>{
        e.preventDefault();const form=e.currentTarget;const data=Object.fromEntries(new FormData(form))
        act(async()=>{const r=await request.post(api('cases'),{teacher_id:Number(teacherId),introduction:data.introduction});form.reset();setTeacherId('');openCase(r.data.id)},'求助已发送，等待老师接受')
      }}>
        <label>选择心理辅导老师 <select required value={teacherId} onChange={e=>setTeacherId(e.target.value)}><option value="">请选择</option>{teachers.map(t=><option key={t.id} value={t.id}>{t.name} · {t.online?'近期在线':'暂不在线'}</option>)}</select></label>
        {activeTeacher&&<small>{activeTeacher.online?'老师近期在平台活动，不代表能即时回复。':'老师可在下次登录后处理。'}</small>}
        <textarea required maxLength={2000} rows={4} name="introduction" placeholder="可以简单描述你希望得到的帮助。该内容将发送给所选老师。" aria-label="求助内容"/>
        <button disabled={busy||loading||!teachers.length}>发起求助</button>
      </form>{!teachers.length&&!loading&&<p>暂无可选老师。</p>}</section>}
      <div className="support-layout"><aside className="support-card"><h3>{isTeacher?'求助列表':'求助记录'}</h3>
        <label>状态 <select value={filters} onChange={e=>setFilters(e.target.value)}><option value="all">全部</option>{Object.entries(CASE_STATUS).map(([key,value])=><option key={key} value={key}>{value}</option>)}</select></label>
        {!visibleCases.length&&!loading&&<p>暂无记录</p>}
        {visibleCases.map(c=><button className="support-list-item" key={c.id} aria-pressed={selected===c.id} onClick={()=>openCase(c.id)}>
          <strong>{isTeacher?c.student:c.teacher}<Badge count={c.unread?1:0}/></strong><span>{c.origin==='request'?'主动求助':'关怀邀请'} · {CASE_STATUS[c.status]}</span><small>{fmt(c.updated)}</small>
        </button>)}
      </aside><section className={'support-card support-detail'+(activeCase?' in-chat':'')}>
        {activeCase&&<header className="phone-only chat-title"><button onClick={()=>switchTab('cases')}>‹ 返回</button><strong>{isTeacher?activeCase.student:activeCase.teacher}</strong></header>}
        {activeCase&&error&&<p className="phone-only" role="alert">{error}</p>}
        {!activeCase?<p>{selected?'正在读取会话…':'选择一条求助记录，查看处理进度或会话。'}</p>:<>
          <h3>{activeCase.origin==='request'?'主动求助':'关怀邀请'} · {CASE_STATUS[activeCase.status]}</h3>
          <p className="support-text">{activeCase.introduction}</p>
          <small>{fmt(activeCase.created)}</small>
          {isTeacher&&<Timeline item={activeCase} fmt={fmt} status={CASE_STATUS[activeCase.status]}/>}
          {isTeacher&&activeCase.warning_id&&<p><Link to={'/warning?case='+activeCase.warning_id}>查看关联预警</Link></p>}
          {activeCase.status==='pending'&&<div className="support-actions">
            {recipient?<><Action label="接受并建立会话" action="accept" busy={busy} onAction={caseAction}/><Action label="婉拒" action="decline" confirmText="确认婉拒本次邀请或求助？" busy={busy} onAction={caseAction}/></>:<Action label="撤回" action="cancel" confirmText="确认撤回？" busy={busy} onAction={caseAction}/>}
          </div>}
          {['active','closed'].includes(activeCase.status)&&<>
            <div onScroll={e=>{const b=e.currentTarget;follow.current=b.scrollHeight-b.scrollTop-b.clientHeight<64}} className="support-chat" role="log" aria-label="师生私密会话">
              {!activeCase.messages.length&&<p>会话已建立，可以开始沟通。</p>}
              {activeCase.messages.map(m=><article key={m.id} className={m.sender===(isTeacher?'teacher':'student')?'mine':''}><small className="chat-meta">{messageSender(m,activeCase,auth)} · {fmt(m.created)}</small><p className="support-text">{m.content}</p></article>)}
              <div ref={chatEnd}/>
            </div>
            {activeCase.status==='active'&&<><form className="chat-write" onSubmit={e=>{e.preventDefault();act(async()=>{await request.post(api('cases/'+selected+'/messages'),{content:message});follow.current=true;setMessage('')},'消息已发送')}}>
              <textarea disabled={busy} aria-label="私密消息" rows={3} required maxLength={3000} value={message} onChange={e=>setMessage(e.target.value)} placeholder="输入消息…"/>
              <button disabled={busy||!message.trim()}>发送</button>
            </form><Action label="结束本次求助" action="close" confirmText="结束后无法继续发送消息，需要时可以重新发起求助。确定结束？" busy={busy} onAction={caseAction}/></>}
            {isTeacher&&<form onSubmit={e=>{e.preventDefault();act(()=>request.put(api('cases/'+selected+'/note'),{note}),'辅导备注已保存')}}><h4>辅导过程记录（仅本老师可见）</h4><textarea aria-label="辅导过程记录" rows={4} maxLength={4000} value={note} onChange={e=>setNote(e.target.value)}/><button disabled={busy}>保存记录</button></form>}
          </>}
          {activeCase.status==='closed'&&<section className="support-feedback"><h4>求助反馈</h4>
            {activeCase.rating!==null?<><p>{activeCase.rating} / 5 分</p><p className="support-text">{activeCase.feedback||'未填写文字反馈'}</p></>:isTeacher?<p>学生尚未提交反馈。</p>:<form onSubmit={e=>{e.preventDefault();const f=e.currentTarget;act(()=>request.put(api('cases/'+selected+'/feedback'),{rating,feedback:new FormData(f).get('feedback')}),'反馈已提交')}}>
              <label>本次支持帮助程度 <select value={rating} onChange={e=>setRating(Number(e.target.value))}>{[5,4,3,2,1].map(n=><option key={n} value={n}>{n} 分</option>)}</select></label><textarea name="feedback" maxLength={2000} rows={3} placeholder="可选：分享你的感受" aria-label="反馈内容"/><button disabled={busy}>提交反馈</button>
            </form>}
          </section>}
        </>}
      </section></div>
    </>}
    {tab==='appointments'&&<>
      {isTeacher&&<Calendar slots={slots} bookings={bookings} date={date} choose={choose}/>}
      <section className="support-card"><h3>{isTeacher?'发布咨询时间':'选择预约时间'}</h3>
        {isTeacher?<form onSubmit={e=>{
          e.preventDefault();const f=e.currentTarget;const data=Object.fromEntries(new FormData(f))
          // The displayed appointment schedule is explicitly Beijing time.
          act(async()=>{await request.post(api('slots'),{starts_at:data.start+':00+08:00',mode:data.mode});f.reset()},'时间已发布')
        }}>
          <label>北京时间（整点或半点，30 分钟）<input type="datetime-local" name="start" step="1800" required/></label>
          <input name="mode" required maxLength={120} placeholder="咨询方式或校内地点（学生可见）" aria-label="咨询方式"/>
          <button disabled={busy}>发布时段</button>
        </form>:<form onSubmit={e=>{e.preventDefault();const f=e.currentTarget;act(async()=>{await request.post(api('bookings'),{slot_id:Number(slotId),reason:new FormData(f).get('reason')});setSlotId('');f.reset()},'预约申请已提交')}}>
          <label>可预约时段（北京时间）<select required value={slotId} onChange={e=>setSlotId(e.target.value)}><option value="">请选择</option>{slots.map(s=><option key={s.id} value={s.id}>{s.teacher} · {fmt(s.starts_at)} · {s.mode}</option>)}</select></label>
          <textarea name="reason" maxLength={1000} rows={3} placeholder="预约说明（可选，仅预约老师可见）" aria-label="预约说明"/>
          <button disabled={busy||!slots.length}>申请预约</button>
        </form>}
        {isTeacher&&shownSlots.map(s=><article key={s.id} className="support-slot"><span>{fmt(s.starts_at)} · {s.mode} · {s.available?'可预约':'已占用或关闭'}</span>{s.available&&<button disabled={busy} onClick={()=>act(()=>request.delete(api('slots/'+s.id)),'时段已关闭')}>关闭时段</button>}</article>)}
        {!shownSlots.length&&!loading&&<p>暂无可预约时段。</p>}
      </section>
      <section className="support-card"><h3>{isTeacher?'学生预约申请':'我的预约记录'}</h3>
        {!shownBookings.length&&!loading&&<p>暂无预约</p>}
        {shownBookings.map(b=><article key={b.id} className="support-slot"><div><strong>{isTeacher?b.student:b.teacher} · {BOOK_STATUS[b.status]}</strong><p>{fmt(b.starts_at)} – {fmt(b.ends_at)}（北京时间）</p><p>{b.mode}</p><p className="support-text">{b.reason}</p></div><div className="support-actions">
          {isTeacher&&b.status==='pending'&&<><Action label="确认预约" action="confirm" busy={busy} onAction={a=>bookingAction(b.id,a)}/><Action label="婉拒" action="decline" busy={busy} onAction={a=>bookingAction(b.id,a)}/></>}
          {['pending','confirmed'].includes(b.status)&&<Action label="取消" action="cancel" busy={busy} confirmText="确定取消预约？" onAction={a=>bookingAction(b.id,a)}/>}
          {isTeacher&&b.status==='confirmed'&&new Date(b.starts_at)<=new Date()&&<Action label="标记完成" action="complete" busy={busy} onAction={a=>bookingAction(b.id,a)}/>}
        </div></article>)}
      </section>
    </>}
  </section>
}
