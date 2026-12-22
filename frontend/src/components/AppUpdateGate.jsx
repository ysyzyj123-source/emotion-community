import {useEffect,useRef,useState} from 'react'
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
    async hasInstallPermission(){return{granted:true}},
    addListener(event,callback){
      window.__APP_UPDATER_WEB_LISTENERS__=window.__APP_UPDATER_WEB_LISTENERS__||{}
      window.__APP_UPDATER_WEB_LISTENERS__[event]=callback
      return Promise.resolve({remove(){delete window.__APP_UPDATER_WEB_LISTENERS__?.[event]}})
    },
    async download({url,sha256,versionCode}){
      const s=state();s.downloads=s.downloads||[];s.downloads.push({url,sha256,versionCode})
      if(s.downloadError)throw new Error(s.downloadError)
      for(const p of [8,32,64,100]){
        await new Promise(r=>setTimeout(r,70))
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

export default function AppUpdateGate(){
  const native=Capacitor.getPlatform()==='android'
  const [latest,setLatest]=useState(null)
  const [current,setCurrent]=useState(null)
  const [open,setOpen]=useState(false)
  const [phase,setPhase]=useState('idle')
  const [progress,setProgress]=useState(0)
  const [message,setMessage]=useState('')
  const dismissedRef=useRef(0)
  const pendingRef=useRef(null)
  const progressListener=useRef(null)
  const phaseRef=useRef('idle')
  const latestRef=useRef(null)
  useEffect(()=>{phaseRef.current=phase},[phase])
  useEffect(()=>{latestRef.current=latest},[latest])

  useEffect(()=>{
    if(!native)return
    let alive=true

    async function check(){
      try{
        const info=await AppUpdater.getVersionInfo()
        if(!alive)return
        const code=Number(info?.versionCode)
        if(!Number.isFinite(code)||code<=0)return
        setCurrent({versionCode:code,versionName:info?.versionName||''})
        const r=await request.get('/app/version/latest',{params:{platform:'android',currentVersionCode:code}})
        if(!alive)return
        const latestInfo=r.data?.latest
        if(latestInfo&&shouldUpdate(code,latestInfo.version_code)){
          const changed=dismissedRef.current!==latestInfo.version_code
          setLatest(latestInfo)
          if(changed)setOpen(true)
        }
      }catch{/* 离线/服务不可用时静默，回到前台再检查 */}
    }

    async function installFile(filePath){
      if(!filePath)return
      try{
        const res=await AppUpdater.install({filePath})
        if(res?.permissionRequired){
          setPhase('permission');setMessage('请在系统设置中允许本应用安装未知来源应用，授权后返回会自动继续安装。')
          return
        }
        setPhase('installing');setMessage('已打开系统安装界面，请点击“更新”完成升级。')
      }catch(e){
        setPhase('error');setMessage(e?.message||'无法调起系统安装界面，请重试')
      }
    }

    async function afterResume(){
      if(pendingRef.current&&phaseRef.current==='permission'){
        try{
          const perm=await AppUpdater.hasInstallPermission()
          if(perm?.granted){await installFile(pendingRef.current);return}
        }catch{}
        return
      }
      if(pendingRef.current)return
      if(phaseRef.current==='idle'||phaseRef.current==='error')check()
    }

    async function onState({isActive}){
      if(isActive)await afterResume()
    }

    check()
    let stateSub=null
    App.addListener('appStateChange',onState).then(h=>{stateSub=h}).catch(()=>{})
    return()=>{
      alive=false
      stateSub?.remove?.()
      progressListener.current?.remove?.()
      progressListener.current=null
    }
  },[])

  if(!native||!latest)return null

  async function startDownload(){
    if(!latestRef.current||phaseRef.current==='downloading')return
    const info=latestRef.current
    setPhase('downloading');setProgress(0);setMessage('')
    try{
      if(!progressListener.current){
        try{
          progressListener.current=await AppUpdater.addListener('downloadProgress',e=>{
            setProgress(Math.max(0,Math.min(100,Math.round(Number(e?.percent)||0))))
          })
        }catch{}
      }
      const result=await AppUpdater.download({url:info.url,sha256:info.sha256,versionCode:info.version_code,size:info.size})
      if(!result?.filePath)throw new Error('下载失败')
      pendingRef.current=result.filePath
      setProgress(100)
      const res=await AppUpdater.install({filePath:result.filePath})
      if(res?.permissionRequired){
        setPhase('permission');setMessage('请在系统设置中允许本应用安装未知来源应用，授权后返回会自动继续安装。')
      }else{
        setPhase('installing');setMessage('已打开系统安装界面，请点击“更新”完成升级。')
      }
    }catch(e){
      setPhase('error');setMessage(e?.message||'下载或校验失败，请检查网络后重试')
    }
  }

  async function continueInstall(){
    if(!pendingRef.current)return
    try{
      const res=await AppUpdater.install({filePath:pendingRef.current})
      if(res?.permissionRequired){setPhase('permission');setMessage('尚未获得“安装未知应用”权限，请授权后返回再试。');return}
      setPhase('installing');setMessage('已打开系统安装界面，请点击“更新”完成升级。')
    }catch(e){setPhase('error');setMessage(e?.message||'无法调起系统安装界面，请重试')}
  }

  function dismiss(){dismissedRef.current=latest.version_code;setOpen(false);setPhase('idle');setMessage('')}

  if(!open){
    return <button className="app-update-pill" onClick={()=>setOpen(true)}>发现新版本 {latest.version_name} · 查看更新</button>
  }
  return <div className="app-update-mask">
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
        {phase==='permission'&&<button className="primary" onClick={continueInstall}>继续安装</button>}
        {phase==='installing'&&<button className="primary" onClick={continueInstall}>重新打开安装</button>}
        {phase!=='downloading'&&!latest.force&&<button onClick={dismiss}>稍后</button>}
      </div>
      <p className="app-update-tip">升级需要允许“安装未知应用”，并由系统安装器确认一次；升级不会清除账号登录状态。</p>
    </section>
  </div>
}
