import React from 'react'

export const NAME_HELP = '每侧任选两个汉字、两位数字或 1–6 个英文字母，不可混填。'
const part = '(?:[\\u3400-\\u4dbf\\u4e00-\\u9fff\\u{20000}-\\u{323af}]{2}|[0-9]{2}|[A-Za-z]{1,6})'
const pattern = new RegExp('^(' + part + ')的(' + part + ')$', 'u')
const partPattern = new RegExp('^' + part + '$', 'u')

export const emptyName = () => ({left: '', right: ''})
export function parseName(value) {
  const match = typeof value === 'string' && value.match(pattern)
  return match && match[0] === value ? {left: match[1], right: match[2]} : emptyName()
}
export const formatName = ({left,right}) => left + '的' + right
export const validPart = value => typeof value === 'string' && value.match(partPattern)?.[0] === value
export const validName = ({left,right}) => validPart(left) && validPart(right)

export default function NicknameFields({value, onChange, autoComplete='off', help=true, label='昵称'}) {
  const update = (side, text) => onChange({...value,[side]:text})
  function paste(e) {
    const text=e.clipboardData.getData('text')
    const parsed=parseName(text)
    if(validName(parsed)) {
      e.preventDefault()
      onChange(parsed)
    }
  }
  return <div className="nickname-field">
    <div className="nickname-parts" role="group" aria-label={label}>
      <input aria-label={label+'左侧'} autoComplete={autoComplete} autoCapitalize="none" spellCheck={false} maxLength={6}
        required placeholder="左侧" value={value.left} onPaste={paste}
        onChange={e=>update('left',e.target.value)}/>
      <span aria-hidden="true">的</span>
      <input aria-label={label+'右侧'} autoComplete="off" autoCapitalize="none" spellCheck={false} maxLength={6}
        required placeholder="右侧" value={value.right} onPaste={paste}
        onChange={e=>update('right',e.target.value)}/>
    </div>
    {help && <small>{NAME_HELP}</small>}
  </div>
}
