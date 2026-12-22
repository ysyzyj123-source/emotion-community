import {useEffect,useRef,useState} from 'react'
import request from '../api/request'
import './app-update.css'

const fmtSize=n=>n==null?'-':(n/1048576).toFixed(2)+' MB'
const fmtTime=s=>s?s.replace('T',' ').slice(0,16):'-'

export default function AppUpdatePanel({data,refresh,say}){
  const [file,setFile]=useState(null)
  const [versionCode,setVersionCode]=useState('')
  const [versionName,setVersionName]=useState('')
  const [notes,setNotes]=useState('')
  const [force,setForce]=useState(false)
  const [busy,setBusy]=useState(false)
  const [progress,setProgress]=useState(0)
  const [msg,setMsg]=useState('')
  const [error,setError]=useState('')
  const fileRef=useRef(null)
  const items=data?.items||[]
  const latest=data?.latest
  useEffect(()=>{if(latest&&!versionCode)setVersionCode(String(latest.version_code+1))},[latest?.version_code])

  function pick(e){
    const f=e.target.files?.[0]||null
    setFile(f);setError('');setMsg('')
    if(f&&!versionName){
      const m=f.name.match(/(\d+\.\d+(?:\.\d+)?)/)
      if(m)setVersionName(m[1])
    }
  }
  async function submit(e){
    e.preventDefault();setError('');setMsg('')
    if(!file)return setError('请选择 APK 文件')
    if(!/^\d+$/.test(versionCode.trim())||!versionName.trim())return setError('请填写正确的 versionCode 和 versionName')
    const fd=new FormData()
    fd.append('file',file);fd.append('versionCode',versionCode.trim());fd.append('versionName',versionName.trim())
    fd.append('notes',notes);fd.append('force',force?'1':'0')
    setBusy(true);setProgress(0)
    try{
      const r=await request.post('/admin/app-releases',fd,{onUploadProgress:e=>{if(e.total)setProgress(Math.round(e.loaded/e.total*100))}})
      const text='已发布 '+r.data.version_name+'（versionCode '+r.data.version_code+'）'
      setMsg(text);say?.(text)
      setFile(null);setVersionCode('');setVersionName('');setNotes('');setForce(false);setProgress(0)
      if(fileRef.current)fileRef.current.value=''
      refresh?.()
    }catch(err){setError(err.response?.data?.msg||'上传失败，请检查网络和 APK 文件')}
    finally{setBusy(false)}
  }
  async function activate(it){
    if(!window.confirm('确认把 '+it.version_name+'（versionCode '+it.version_code+'）设为最新版本？'))return
    setError('');setMsg('')
    try{const r=await request.post('/admin/app-releases/'+it.id+'/activate');const text='已将 '+r.data.version_name+' 设为最新版本';setMsg(text);say?.(text);refresh?.()}
    catch(err){setError(err.response?.data?.msg||'设置失败')}
  }

  return <div className="app-update-panel">
    <div className="ops-line ops-bar"><span>Android 更新包 · 当前最新：{latest?`${latest.version_name}（versionCode ${latest.version_code}）`:'尚未发布'}</span></div>
    {msg&&<output>{msg}</output>}
    {error&&<p role="alert" className="app-update-error">{error}</p>}
    <form className="app-update-form" onSubmit={submit}>
      <h3>上传新版本 APK</h3>
      <p className="app-update-hint">请上传使用同一签名 keystore、且 versionCode 大于当前最新版本的正式 APK。发布后，所有低于该版本的 Android 客户端会在启动或回到前台时收到更新提示；版本信息以 APK 实际内容为准并会由服务端校验。</p>
      <label>APK 文件<input ref={fileRef} type="file" accept=".apk,application/vnd.android.package-archive" onChange={pick}/></label>
      {file&&<p className="app-update-file">已选择：{file.name}（{fmtSize(file.size)}）</p>}
      <div className="app-update-fields">
        <label>versionCode<input name="versionCode" type="number" min="1" value={versionCode} onChange={e=>setVersionCode(e.target.value)} placeholder={latest?`当前 ${latest.version_code}，新版本更大`:'如 13'}/></label>
        <label>versionName<input name="versionName" type="text" maxLength={32} value={versionName} onChange={e=>setVersionName(e.target.value)} placeholder="如 1.0.12"/></label>
        <label className="app-update-check"><input type="checkbox" checked={force} onChange={e=>setForce(e.target.checked)}/>强制更新（不更新无法继续使用）</label>
      </div>
      <label>更新说明<textarea rows={3} maxLength={2000} value={notes} onChange={e=>setNotes(e.target.value)} placeholder="本次更新内容（会显示在 App 的更新弹窗里）"/></label>
      {busy&&progress>0&&<p className="app-update-progress">上传中 {progress}%</p>}
      <div className="ops-line"><button className="primary" disabled={busy}>{busy?'上传发布中…':'上传并发布'}</button><span className="app-update-hint">发布后不可直接删除，可上传更高版本或把旧版本“设为最新”回滚。</span></div>
    </form>
    <div className="app-update-list">
      <h3>已发布版本</h3>
      {!items.length&&<p className="ops-empty">暂无已发布版本</p>}
      {items.map(it=><div className="ops-row app-update-row" key={it.id}>
        <div>
          <div className="app-update-title"><strong>{it.version_name}</strong><span className="app-update-code">versionCode {it.version_code}</span>{it.is_latest&&<span className="app-update-latest">当前最新</span>}{it.force&&<span className="app-update-force">强制</span>}</div>
          <p className="app-update-notes">{it.notes||'无更新说明'}</p>
          <small>{fmtSize(it.size)} · {fmtTime(it.created_at)} · SHA-256 {it.sha256?.slice(0,12)}…</small>
        </div>
        <div className="app-update-actions">
          <a href={it.url} target="_blank" rel="noreferrer">下载 APK</a>
          {!it.is_latest&&<button onClick={()=>activate(it)}>设为最新</button>}
        </div>
      </div>)}
    </div>
  </div>
}
