import {useRef,useState} from 'react'
import {Link} from 'react-router-dom'
import {Welcome} from '../Brand'
import {ThemeControl} from '../ThemeControl'
import request from '../api/request'
import './teacher-application.css'

export default function TeacherApplication(){
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[submitted,setSubmitted]=useState(false)
  const lock=useRef(false),dialog=useRef(null)
  async function submit(e){
    e.preventDefault()
    if(lock.current)return
    lock.current=true;setBusy(true);setError('')
    const data=Object.fromEntries(new FormData(e.currentTarget))
    try{
      await request.post('/auth/teacher-applications',data)
      setSubmitted(true);dialog.current.showModal()
    }catch(e){setError(e.response?.data?.msg||'申请发送失败，请重试')}
    finally{lock.current=false;setBusy(false)}
  }
  return <div className="auth-page teacher-application-page">
    <ThemeControl floating/><Welcome/>
    <div className="auth-card teacher-application-card">
      <Link to="/login" state={{role:'teacher'}}>‹ 返回登录</Link>
      <h2>心理辅导老师认证</h2>
      <form onSubmit={submit}>
        <fieldset disabled={busy||submitted}>
          <label>姓名<input name="name" autoComplete="name" required maxLength={64} placeholder="真实姓名"/></label>
          <label>所属学校 / 单位<input name="institution" autoComplete="organization" required maxLength={150}/></label>
          <label>心理咨询资质 / 职务<input name="qualification" required maxLength={200}/></label>
          <label>联系邮箱<input name="email" type="email" autoComplete="email" required maxLength={254}/></label>
          <label>个人履历<textarea name="resume" required maxLength={6000} rows={5} placeholder="教育经历、专业资质及心理辅导工作经历"/></label>
          {error&&<p className="error" role="alert">{error}</p>}
          <button type="submit">{submitted?'申请已发送':busy?'发送中…':'发送申请'}</button>
        </fieldset>
      </form>
      <dialog ref={dialog} className="cert-dialog">
        <h3>申请已发送</h3>
        <p>审核员将会在24小时内处理您的申请，请留意邮箱信息</p>
        <Link to="/login" state={{role:'teacher'}}>返回登录</Link>
        <button type="button" onClick={()=>dialog.current.close()}>确定</button>
      </dialog>
    </div>
  </div>
}
