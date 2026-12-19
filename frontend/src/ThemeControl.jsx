import { useEffect, useState } from 'react'

const modes = {system: '跟随系统', light: '浅色', dark: '深色'}

export function ThemeControl({floating = false}) {
  const [mode, setMode] = useState(() => {
    try {
      const saved = localStorage.getItem('empathia-theme')
      return Object.hasOwn(modes, saved) ? saved : 'system'
    } catch { return 'system' }
  })
  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    const apply = () => document.documentElement.dataset.theme =
      mode === 'system' ? (media.matches ? 'dark' : 'light') : mode
    apply()
    try { localStorage.setItem('empathia-theme', mode) } catch {}
    media.addEventListener('change', apply)
    return () => media.removeEventListener('change', apply)
  }, [mode])
  return <label className={floating ? 'theme-control theme-floating' : 'theme-control'}>
    <span aria-hidden="true">{mode === 'dark' ? '☾' : '☼'}</span>
    <select aria-label="外观主题" value={mode} onChange={e => setMode(e.target.value)}>
      {Object.entries(modes).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
    </select>
  </label>
}
