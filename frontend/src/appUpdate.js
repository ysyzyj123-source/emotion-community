/** Pure helpers for Android in-app update checks. */
export function shouldUpdate(currentVersionCode, latestVersionCode) {
  const current = Number(currentVersionCode)
  const latest = Number(latestVersionCode)
  return Number.isFinite(current) && Number.isFinite(latest) && latest > current
}

export function bytesText(bytes) {
  const n = Number(bytes)
  if (!Number.isFinite(n) || n <= 0) return ''
  if (n >= 1024 * 1024) return (n / 1024 / 1024).toFixed(2) + ' MB'
  if (n >= 1024) return (n / 1024).toFixed(0) + ' KB'
  return n + ' B'
}

export function versionLabel(info) {
  if (!info) return ''
  const name = info.versionName || info.version_name || ''
  const code = info.versionCode ?? info.version_code
  return name ? `${name}（${code}）` : String(code ?? '')
}
