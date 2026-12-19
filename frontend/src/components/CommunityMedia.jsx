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
      <label>{processing ? '处理附件中…' : '添加图片'}<input type="file" accept="image/jpeg,image/png,image/webp" multiple disabled={disabled || recording || processing || media.filter(x => x.kind === 'image').length >= 3} onChange={e => addFiles(e, 'image')} /></label>
      <button type="button" disabled={disabled || processing} onClick={recording ? stop : start}>{recording ? '结束录音' : '录音'}</button>
      <label>上传语音<input type="file" accept="audio/webm,audio/ogg,audio/mp4,audio/wav,audio/mpeg,audio/x-m4a,audio/x-wav" disabled={disabled || recording || processing} onChange={e => addFiles(e, 'audio')} /></label>
    </div>
    <small>最多 3 张图片（原图每张 20 MB，自动压缩）和 1 条语音（8 MB）。录音最长 60 秒。</small>
    <div className="media-attachments">{media.map((item, i) => <div className="media-tile" key={`${item.kind}-${i}`}>
      {item.kind === 'image' ? <img src={`data:${item.mime};base64,${item.data}`} alt="待审核图片" /> : <audio src={`data:${item.mime};base64,${item.data}`} controls preload="metadata" />}
      <button type="button" disabled={disabled || recording || processing} onClick={() => setMedia(old => old.filter((_, n) => n !== i))}>移除</button>
    </div>)}</div>
    {error && <p role="alert">{error}</p>}
  </div>
}

function PublishedMedia({ item, mediaBase, eager }) {
  const dialog=useRef(null)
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
  return item.kind === 'image' ? <><button type="button" className="zoom" onClick={()=>dialog.current.showModal()} aria-label="查看大图"><img className="published-image" src={src} alt="社区分享图片" /></button><dialog className="photo" ref={dialog} onCancel={e=>e.stopPropagation()} onClick={()=>dialog.current.close()}><button type="button">关闭大图</button><img src={src} alt="社区分享图片"/></dialog></> : <audio controls preload="metadata" src={src} />
}

export function MediaDisplay({ media, mediaBase='/post/media', eager=false }) {
  if (!media?.length) return null
  return <div className="media-attachments" onClick={e => e.stopPropagation()}>{media.map(item => <PublishedMedia key={`${mediaBase}/${item.id}`} item={item} mediaBase={mediaBase} eager={eager} />)}</div>
}

