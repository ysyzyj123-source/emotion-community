import logo from '../assets/empathia-logo.png'
import './avatar.css'

export default function Avatar({appearance, className = ''}) {
  const {avatar, frame} = appearance || {}
  return <span className={['portrait', frame?.id, className].filter(Boolean).join(' ')} aria-hidden="true">
    {avatar?.preview ? <span className="portrait-equipped">{avatar.preview}</span> : <img src={logo} alt="" />}
  </span>
}
