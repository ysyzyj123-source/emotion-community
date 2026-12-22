import {createContext,useContext,useEffect,useRef,useState} from 'react'
import {Capacitor,registerPlugin} from '@capacitor/core'
import {App} from '@capacitor/app'
import request from '../api/request'
import {shouldUpdate,bytesText,versionLabel} from '../appUpdate'
import './app-update-gate.css'

// Web implementation is a test seam used only when window.__APP_UPDATER_WEB_MOCK__ is set.
// On Android the native AppUpdater plugin header takes precedence and this is never used.
const webUpdater=()=>{
  const state=()=>window.__APP_UPDATER_WEB_MOCK__||{}
  return{
    async getVersionInfo(){
      const s=state()
      if(!s.current)throw new Error('未配置模拟更新')
      return s.current
    },
    async cancelDownload(){state().cancelled=true},
    addListener(event,callback){
      window.__APP_UPDATER_WEB_LISTENERS__=window.__APP_UPDATER_WEB_LISTENERS__||{}
      window.__APP_UPDATER_WEB_LISTENERS__[event]=callback
      return Promise.resolve({remove(){delete window.__APP_UPDATER_WEB_LISTENERS__?.[event]}})
    },
    async download({url,sha256,versionCode}){
      const s=state();s.downloads=s.downloads||[];s.downloads.push({url,sha256,versionCode})
      s.cancelled=false
      if(s.downloadError)throw new Error(s.downloadError)
      for(const p of [8,32,64,100]){
        await new Promise(r=>setTimeout(r,70))
        if(s.cancelled)throw new Error('已取消下载')
        window.__APP_UPDATER_WEB_LISTENERS__?.downloadProgress?.({percent:p})
      }
      return{filePath:s.filePath||('/mock/cache/updates/empathia-'+versionCode+'.apk')}
    },
    async install({filePath}){
      const s=state();s.installs=s.installs||[];s.installs.push(filePath)
      return s.permissionRequired?{permissionRequired:true,started:false}:{permissionRequired:false,started:true}
    },
  }
}
const AppUpdater=registerPlugin('AppUpdater',{web:webUpdater})

const AppUpdateContext=createContext(null)

export function CheckUpdateButton(){
  const update=useContext(AppUpdateContext)
  if(!update)return null
  return <span className="profile-app-update">
    <button type="button" disabled={update.checking} onClick={update.check}>
      {update.checking?'检查中…':'检查更新'}
    </button>
    {update.message&&<span role="status">{update.message}</span>}
  </span>
}

export default function AppUpdateGate({children}){
  const native=Capacitor.getPlatform()==='android'
  const [latest,setLatest]=useState(null)
  const [current,setCurrent]=useState(null)
  const [open,setOpen]=useState(false)
  const [phase,setPhase]=useState('idle')
  const [progress,setProgress]=useState(0)
  const [message,setMessage]=useState('')
  const dismissedRef=useRef(null)
  const latestRef=useRef(null)
  const operation=useRef(null)
  const checkSequence=useRef(0)
  const [checking,setChecking]=useState(false)
  const [checkMessage,setCheckMessage]=useState('')

  async function check({manual=false, alive=()=>true}={}){
    if(operation.current)return
    const sequence=++checkSequence.current
    const active=()=>alive()&&sequence===checkSequence.current&&!operation.current
    if(manual){setChecking(true);setCheckMessage('')}
    try{
      const info=await AppUpdater.getVersionInfo()
      const code=Number(info?.versionCode)
      if(!Number.isInteger(code)||code<=0)throw new Error('无法读取当前版本')
      const r=await request.get('/app/version/latest',{params:{platform:'android',currentVersionCode:code}})
      if(!active())return
      setCurrent(info)
      const candidate=r.data?.latest
      const next=candidate&&shouldUpdate(code,candidate.version_code)?candidate:null
      const previous=latestRef.current
      latestRef.current=next
      setLatest(next)
      if(!next||previous?.version_code!==next.version_code||previous?.sha256!==next.sha256){
        setPhase('idle')
        setMessage('')
      }
      if(!next){
        setOpen(false)
        dismissedRef.current=null
        if(manual)setCheckMessage('已是最新版本')
      }else if(manual||next.force||dismissedRef.current!==next.version_code){
        setOpen(true)
      }
    }catch{
      if(active()&&manual)setCheckMessage('检查更新失败，请检查网络后重试')
    }finally{
      if(active())setChecking(false)
    }
  }

  useEffect(()=>{
    if(!native)return
    let alive=true
    let stateSub
    const refresh=()=>check({alive:()=>alive})
    refresh()
    App.addListener('appStateChange',({isActive})=>{
      if(!isActive||!alive)return
      if(operation.current)operation.current.refresh=refresh
      else refresh()
    }).then(handle=>{
      if(alive)stateSub=handle
      else handle.remove()
    }).catch(()=>{})
    return()=>{alive=false;stateSub?.remove()}
  },[native])

  async function startDownload(){
    if(operation.current||!latestRef.current)return
    const info=latestRef.current
    const task={cancelled:false}
    operation.current=task
    ++checkSequence.current
    setChecking(false)
    setPhase('downloading');setProgress(0);setMessage('')
    let listener
    try{
      listener=await AppUpdater.addListener('downloadProgress',e=>{
        setProgress(Math.max(0,Math.min(100,Math.round(Number(e?.percent)||0))))
      }).catch(()=>null)
      if(task.cancelled)return
      const result=await AppUpdater.download({url:info.url,sha256:info.sha256,versionCode:info.version_code,size:info.size})
      if(task.cancelled)return
      if(!result?.filePath)throw new Error('下载失败')
      task.installing=true
      setPhase('opening')
      const res=await AppUpdater.install({filePath:result.filePath})
      if(res?.permissionRequired){
        setPhase('permission')
        setMessage('在系统设置中允许安装未知应用，然后返回点击继续安装。')
      }else if(res?.started){
        setPhase('installing')
        setMessage('请在系统安装界面确认更新。若已取消，可重新打开安装。')
      }else{
        throw new Error('无法打开系统安装界面')
      }
    }catch(e){
      if(!task.cancelled){
        setPhase('error')
        setMessage(e?.message||'下载或安装失败，请重试')
      }
    }finally{
      operation.current=null
      if(task.cancelled){
        setPhase('idle')
        setMessage('已取消下载')
      }
      task.refresh?.()
      try{await listener?.remove()}catch{}
    }
  }

  function cancel(){
    const task=operation.current
    if(!task||task.installing||task.cancelled)return
    task.cancelled=true
    setPhase('cancelling')
    AppUpdater.cancelDownload().catch(()=>{})
  }

  function dismiss(){
    dismissedRef.current=latest.version_code
    ++checkSequence.current
    setChecking(false)
    setOpen(false);setPhase('idle');setMessage('')
  }

  const update=native?{checking,message:checkMessage,check:()=>check({manual:true})}:null
  const working=['downloading','cancelling','opening'].includes(phase)
  return <AppUpdateContext.Provider value={update}>
    {children}
    {native&&open&&latest&&<div className="app-update-mask">
    <section className="app-update-dialog" role="dialog" aria-modal="true" aria-labelledby="app-update-title">
      <h3 id="app-update-title">发现新版本 {latest.version_name}</h3>
      <p className="app-update-version">当前 {versionLabel(current)} → 最新 {versionLabel({versionName:latest.version_name,versionCode:latest.version_code})}</p>
      {latest.force&&<p className="app-update-force">此版本为强制更新，更新后才能继续使用</p>}
      <p className="app-update-notes">{latest.notes||'优化体验与问题修复'}</p>
      {latest.size>0&&<p className="app-update-size">安装包大小：{bytesText(latest.size)}</p>}
      {phase==='downloading'&&<div className="app-update-progress" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow={progress}><div style={{width:progress+'%'}}/><span>{progress}%</span></div>}
      {message&&<p role={phase==='error'?'alert':'status'} className="app-update-message">{message}</p>}
      <div className="app-update-actions">
        {(phase==='idle'||phase==='error')&&<button className="primary" onClick={startDownload}>立即更新</button>}
        {phase==='permission'&&<button className="primary" onClick={startDownload}>继续安装</button>}
        {phase==='installing'&&<button className="primary" onClick={startDownload}>重新打开安装</button>}
        {phase==='downloading'&&<button onClick={cancel}>取消下载</button>}
        {phase==='cancelling'&&<span role="status">正在取消…</span>}
        {!working&&!latest.force&&<button onClick={dismiss}>稍后</button>}
      </div>
      <p className="app-update-tip">升级需要允许“安装未知应用”，并由系统安装器确认一次；升级不会清除账号登录状态。</p>
    </section>
    </div>}
  </AppUpdateContext.Provider>
}
