import { useEffect, useRef, useState } from 'react'
import request from '../api/request'
import './communityMedia.css'

const readAttachment = (file, kind) => new Promise((resolve, reject) => {
  const limit = (kind === 'image' ? 4 : 8) * 1024 * 1024
  if (!file.size || file.size > limit) return reject(new Error(`附件不得超过 ${limit / 1024 / 1024} MB`))
  const reader = new FileReader()
  reader.onerror = () => reject(new Error('读取附件失败'))
  reader.onload = () => resolve({ kind, mime: file.type.split(';')[0], data: String(reader.result).split(',')[1] })
  reader.readAsDataURL(file)
})

// Resize camera photos before base64 encoding or displaying a preview.
const MAX_ORIGINAL_IMAGE_BYTES = 20 * 1024 * 1024
const MAX_IMAGE_SIDE = 1600
async function prepareImage(file) {
  if (!file.size || file.size > MAX_ORIGINAL_IMAGE_BYTES) throw new Error('原图不得超过 20 MB')
  if (!['image/jpeg','image/png','image/webp'].includes(file.type)) throw new Error('请选择 JPG、PNG 或 WebP 图片')
  let source, url, canvas
  try {
    if (typeof createImageBitmap === 'function') {
      try { source = await createImageBitmap(file) } catch {}
    }
    if (!source) {
      url = URL.createObjectURL(file)
      source = await new Promise((resolve, reject) => {
        const image = new Image()
        image.onload = () => resolve(image)
        image.onerror = () => reject(new Error('图片读取失败'))
        image.src = url
      })
    }
    const width = source.naturalWidth || source.width
    const height = source.naturalHeight || source.height
    if (!width || !height) throw new Error('图片尺寸无效')
    const scale = Math.min(1, MAX_IMAGE_SIDE / Math.max(width, height))
    canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(width * scale))
    canvas.height = Math.max(1, Math.round(height * scale))
    const ctx = canvas.getContext('2d', { alpha: false })
    if (!ctx) throw new Error('浏览器无法处理这张图片')
    ctx.fillStyle = '#ffffff'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.drawImage(source, 0, 0, canvas.width, canvas.height)
    const encode = quality => new Promise((resolve, reject) => canvas.toBlob(
      blob => blob && blob.type === 'image/jpeg' ? resolve(blob) : reject(new Error('图片压缩失败')),
      'image/jpeg', quality))
    let blob = await encode(0.84)
    if (blob.size > 1.5 * 1024 * 1024) blob = await encode(0.68)
    return await readAttachment(blob, 'image')
  } finally {
    source?.close?.()
    if (url) URL.revokeObjectURL(url)
    if (canvas) { canvas.width = 0; canvas.height = 0 }
  }
}

export function MediaComposer({ media, setMedia, disabled, onRecording = () => {} }) {
  const [error, setError] = useState('')
  const [recording, setRecording] = useState(false)
  const [processing, setProcessing] = useState(false)
  const processingRef = useRef(false)
  const recorder = useRef(null)
  const stream = useRef(null)
  const timer = useRef(null)
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true
    return () => { alive.current = false; clearTimeout(timer.current); stream.current?.getTracks().forEach(t => t.stop()) }
  }, [])
  const moving=useRef(null)
  function move(from,to){
    if(disabled||recording||processing||from==null||from===to||to<0||to>=media.length)return
    setMedia(old=>{const items=[...old];items.splice(to,0,...items.splice(from,1));return items})
  }
  const stop = () => { if (recorder.current?.state === 'recording') recorder.current.stop() }
  async function addFiles(event, kind) {
    const files = Array.from(event.target.files || [])
    event.target.value = ''
    if (!files.length || processingRef.current || recording || disabled) return
    setError('')
    const remaining = 3 - media.filter(x => x.kind === 'image').length
    if (kind === 'image' && files.length > remaining) {
      setError('最多上传 3 张图片')
      return
    }
    processingRef.current = true
    setProcessing(true)
    onRecording(true)
    try {
      const values = []
      // Process one attachment at a time, especially on mobile browsers.
      for (const file of kind === 'image' ? files : files.slice(0, 1)) {
        values.push(await (kind === 'image' ? prepareImage(file) : readAttachment(file, kind)))
      }
      if (alive.current) setMedia(old => kind === 'image' ? [...old, ...values.slice(0, 3 - old.filter(x => x.kind === 'image').length)] : [...old.filter(x => x.kind !== 'audio'), ...values])
    } catch (e) { if (alive.current) setError(e.message || '附件处理失败') }
    finally {
      processingRef.current = false
      if (alive.current) setProcessing(false)
      onRecording(false)
    }
  }
  async function start() {
    if (recording || processingRef.current) return
    setError(''); setRecording(true); onRecording(true)
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) throw new Error('当前浏览器不支持录音，请上传音频文件')
      const input = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (!alive.current) { input.getTracks().forEach(t => t.stop()); return }
      stream.current = input
      const rec = new MediaRecorder(input)
      recorder.current = rec
      const chunks = []
      rec.ondataavailable = event => { if (event.data.size) chunks.push(event.data) }
      rec.onstop = async () => {
        clearTimeout(timer.current); input.getTracks().forEach(t => t.stop())
        if (!alive.current) return
        try {
          const attachment = await readAttachment(new Blob(chunks, { type: rec.mimeType }), 'audio')
          setMedia(old => [...old.filter(x => x.kind !== 'audio'), attachment])
        } catch (e) { setError(e.message) }
        finally { setRecording(false); onRecording(false) }
      }
      rec.start(); timer.current = setTimeout(stop, 60000)
    } catch (e) {
      stream.current?.getTracks().forEach(t => t.stop()); setRecording(false); onRecording(false)
      setError(e.message || '无法访问麦克风')
    }
  }
  return <div className="community-media-composer">
    <div className="media-tools">
      <label className="phone-only">拍照<input type="file" accept="image/*" capture="environment" disabled={disabled||recording||processing} onChange={e=>addFiles(e,'image')}/></label>
      <label>{processing ? '处理附件中…' : '添加图片'}<input type="file" accept="image/jpeg,image/png,image/webp" multiple disabled={disabled || recording || processing || media.filter(x => x.kind === 'image').length >= 3} onChange={e => addFiles(e, 'image')} /></label>
      <button type="button" disabled={disabled || processing} onClick={recording ? stop : start}>{recording ? '结束录音' : '录音'}</button>
      <label>上传语音<input type="file" accept="audio/webm,audio/ogg,audio/mp4,audio/wav,audio/mpeg,audio/x-m4a,audio/x-wav" disabled={disabled || recording || processing} onChange={e => addFiles(e, 'audio')} /></label>
    </div>
    <small>最多 3 张图片（原图每张 20 MB，自动压缩）和 1 条语音（8 MB）。录音最长 60 秒。</small>
    <div className="media-attachments">{media.map((item, i) => <div className="media-tile" data-tile={i} key={`${item.kind}-${i}`}>
      {item.kind === 'image' ? <img src={`data:${item.mime};base64,${item.data}`} alt="待审核图片" /> : <audio src={`data:${item.mime};base64,${item.data}`} controls preload="metadata" />}
      {media.length>1&&<button type="button" className="phone-only move-tile" aria-label="拖动排序或点击换位" style={{touchAction:'none'}}
        onPointerDown={e=>{moving.current=i;e.currentTarget.setPointerCapture(e.pointerId)}}
        onPointerCancel={()=>moving.current=null}
        onPointerUp={e=>{const el=document.elementFromPoint(e.clientX,e.clientY)?.closest('[data-tile]');if(el&&e.currentTarget.closest('.media-attachments').contains(el))move(moving.current,Number(el.dataset.tile)===i?(i+1)%media.length:Number(el.dataset.tile));moving.current=null}}
        onClick={e=>{if(e.detail===0)move(i,(i+1)%media.length)}}>换位</button>}
      <button type="button" disabled={disabled || recording || processing} onClick={() => setMedia(old => old.filter((_, n) => n !== i))}>移除</button>
    </div>)}</div>
    {error && <p role="alert">{error}</p>}
  </div>
}

function PublishedMedia({ item, mediaBase, eager, open }) {

  const loadingMarker=useRef(null)
  const [src, setSrc] = useState('')
  const [error, setError] = useState(false)
  const [visible, setVisible] = useState(eager)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    if (visible || item.status !== 'approved') return
    if (!window.IntersectionObserver || !loadingMarker.current) {
      setVisible(true)
      return
    }
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        setVisible(true)
        observer.disconnect()
      }
    }, { rootMargin: '240px' })
    observer.observe(loadingMarker.current)
    return () => observer.disconnect()
  }, [item.status, visible])
  useEffect(() => {
    if (item.status !== 'approved' || !visible) return
    let active = true, url
    const controller = new AbortController()
    request.get(`${mediaBase}/${encodeURIComponent(item.id)}`, { responseType: 'blob', timeout: 30000, signal: controller.signal }).then(blob => {
      if (active) { url = URL.createObjectURL(blob); setSrc(url) }
    }).catch(() => { if (active) setError(true) })
    return () => { active = false; controller.abort(); if (url) URL.revokeObjectURL(url) }
  }, [item.id, item.status, visible, attempt, mediaBase])
  if (item.status !== 'approved') return <small>历史附件不可用</small>
  if (error) return <small>附件加载失败 <button type="button" onClick={()=>{setError(false);setAttempt(n=>n+1)}}>重试</button></small>
  if (!src) return <small ref={loadingMarker}>附件加载中…</small>
  return item.kind==='image'?<button type="button" className="zoom" onClick={()=>open(item)} aria-label="查看大图"><img className="published-image" src={src} alt="社区分享图片"/></button>:<audio controls preload="metadata" src={src}/>
}

function Viewer({images,index,base,close}){
  const dialog=useRef(null),start=useRef(null)
  const [pos,move]=useState(index),[zoom,scale]=useState(1),[url,setUrl]=useState('')
  const id=images[pos]?.id
  function step(n){move(p=>(p+n+images.length)%images.length)}
  useEffect(()=>{const el=dialog.current;el.showModal();return ()=>el.close()},[])
  useEffect(()=>{
    const controller=new AbortController()
    let src
    setUrl('');scale(1)
    request.get(base+'/'+encodeURIComponent(id),{responseType:'blob',signal:controller.signal}).then(blob=>{
      if(!controller.signal.aborted){src=URL.createObjectURL(blob);setUrl(src)}
    }).catch(()=>{if(!controller.signal.aborted)setUrl(null)})
    return ()=>{controller.abort();if(src)URL.revokeObjectURL(src)}
  },[id,base])
  return <dialog className="image-stage" aria-label="图片预览" ref={dialog} onCancel={e=>{e.preventDefault();close()}} onKeyDown={e=>{if(e.key==='ArrowLeft')step(-1);if(e.key==='ArrowRight')step(1)}}>
    <div className="image-controls">
      {images.length>1&&<><button type="button" onClick={()=>step(-1)}>上一张</button>{pos+1}/{images.length}<button type="button" onClick={()=>step(1)}>下一张</button></>}
      <button type="button" aria-label="缩小" disabled={zoom<=1} onClick={()=>scale(zoom-.5)}>−</button>
      <button type="button" onClick={()=>scale(1)}>{zoom*100}%</button>
      <button type="button" aria-label="放大" disabled={zoom>=3} onClick={()=>scale(zoom+.5)}>＋</button>
      <button type="button" onClick={close}>关闭</button>
    </div>
    <div className="image-scroll" onTouchStart={e=>start.current=e.touches[0].clientX} onTouchEnd={e=>{const dx=e.changedTouches[0].clientX-start.current;if(zoom===1&&Math.abs(dx)>55)step(dx>0?-1:1)}}>
      {url?<img style={{width:zoom*100+'%',height:zoom*100+'%',maxWidth:'none',maxHeight:'none',objectFit:'contain'}} src={url} alt="分享图片"/>:url===null?'图片加载失败':'加载中…'}
    </div>
  </dialog>
}
export function MediaDisplay({media,mediaBase='/post/media',eager=false}){
  const [id,select]=useState(null)
  if(!media?.length)return null
  const images=media.filter(i=>i.kind==='image'&&i.status==='approved')
  const index=images.findIndex(i=>i.id===id)
  return <div className="media-attachments" onClick={e=>e.stopPropagation()}>
    {media.map(item=><PublishedMedia key={mediaBase+'/'+item.id} item={item} mediaBase={mediaBase} eager={eager} open={i=>select(i.id)}/>)}
    {index>=0&&<Viewer images={images} index={index} base={mediaBase} close={()=>select(null)}/>}
  </div>
}
