const beijing = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
})

export function formatBeijing(value) {
  if (value == null || value === '') return ''
  const time = new Date(value)
  if (!Number.isFinite(time.getTime())) return ''
  const parts = Object.fromEntries(beijing.formatToParts(time).map(p => [p.type, p.value]))
  return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}`
}
