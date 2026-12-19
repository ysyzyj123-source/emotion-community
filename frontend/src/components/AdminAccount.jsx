import { useEffect, useRef, useState } from 'react'
import request from '../api/request'
import './admin-account.css'

export default function AdminAccount({ name, onLogout }) {
  const menu = useRef(null)
  const dialog = useRef(null)
  const form = useRef(null)
  const trigger = useRef(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const outside = e => {
      if (menu.current?.open && !menu.current.contains(e.target)) menu.current.open = false
    }
    const escape = e => {
      if (e.key === 'Escape' && menu.current?.open) {
        menu.current.open = false
        trigger.current?.focus()
      }
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [])

  function openPassword() {
    menu.current.open = false
    form.current.reset()
    setError('')
    dialog.current.showModal()
  }

  async function save(e) {
    e.preventDefault()
    if (busy) return
    const { old, new: password, confirm } = Object.fromEntries(new FormData(e.currentTarget))
    if (password !== confirm) return setError('两次输入的新密码不一致')
    if (old === password) return setError('新密码不能与原密码相同')
    setError('')
    setBusy(true)
    try {
      await request.put('/admin/password', { old, new: password })
      dialog.current?.close()
      onLogout()
    } catch (err) {
      setError(err.response?.data?.msg || '修改失败，请稍后重试')
    } finally {
      setBusy(false)
    }
  }

  return <>
    <details className="admin-account" ref={menu}>
      <summary ref={trigger}>{name}（管理员）<span className="admin-account-chevron" aria-hidden="true"/></summary>
      <div className="admin-account-menu">
        <button type="button" onClick={openPassword}>修改密码</button>
        <button type="button" onClick={onLogout}>退出登录</button>
      </div>
    </details>
    <dialog className="admin-password-dialog" ref={dialog} aria-labelledby="admin-password-title"
      onCancel={e => { if (busy) e.preventDefault() }} onClose={() => { form.current?.reset(); trigger.current?.focus() }}>
      <form ref={form} onSubmit={save}>
        <h2 id="admin-password-title">修改密码</h2>
        <label>原密码<input name="old" type="password" required maxLength={128} autoComplete="current-password" disabled={busy}/></label>
        <label>新密码<input name="new" type="password" required maxLength={128} autoComplete="new-password" disabled={busy}/></label>
        <label>确认新密码<input name="confirm" type="password" required maxLength={128} autoComplete="new-password" disabled={busy}/></label>
        {error && <p role="alert">{error}</p>}
        <footer>
          <button type="button" disabled={busy} onClick={() => dialog.current.close()}>取消</button>
          <button type="submit" disabled={busy}>{busy ? '保存中…' : '保存并重新登录'}</button>
        </footer>
      </form>
    </dialog>
  </>
}
