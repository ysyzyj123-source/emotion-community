import {useEffect,useRef,useState} from 'react'
import request from '../api/request'
import './wellbeing.css'
import DiscussionIcon from '../components/DiscussionIcon'

const TYPES={hug:'拥抱',listen:'倾听',encourage:'鼓励'}
const HOLD=1250
function Embrace({done}){
  return <div className={'embrace'+(done?' complete':'')} aria-hidden="true">
    <svg viewBox="0 0 240 178" fill="none" stroke="currentColor" strokeWidth="4.6" strokeLinecap="round" strokeLinejoin="round">
      <path pathLength="1" d="M8 158 Q35 158 53 158 C60 158 64 145 64 124 Q60 84 88 76 C55 67 68 25 96 31 C123 35 124 71 100 78 Q111 79 123 94 C137 109 157 92 162 102 C169 117 124 128 99 107 L83 94 Q103 115 113 115 C96 125 72 112 77 101 C81 92 98 109 115 92 Q131 77 141 77 C113 70 119 31 146 31 C174 31 181 68 152 78 Q179 83 176 123 Q175 158 188 158 L232 158"/>
    </svg>
  </div>
}
export default function HugActions({postId,own}) {
  const [data,setData]=useState(null),[busy,setBusy]=useState(false)
  const [phase,show]=useState(''),[error,setError]=useState('')
  const timer=useRef(),hide=useRef(),held=useRef(false)
  const url='/wellbeing/hugs/'+postId
  useEffect(()=>{
    let active=true
    request.get(url).then(r=>{if(active)setData(r.data)})
      .catch(()=>{if(active)setError('匿名关怀暂不可用')})
    return ()=>{active=false;clearTimeout(timer.current);clearTimeout(hide.current)}
  },[url])
  async function send(kind){
    if(busy||own||!data||data.mine==='triple')return
    setBusy(true);setError('')
    try{
      const cancel=kind===null||data.mine===kind
      const r=await (cancel?request.delete(url):request.put(url,{kind}))
      setData(r.data)
      if(kind==='triple'){
        show('done')
        hide.current=setTimeout(()=>show(''),1000)
      }
    }catch(e){show('');setError(e.response?.data?.msg||'操作失败')}
    finally{setBusy(false)}
  }
  function stop(){
    clearTimeout(timer.current)
    show(current=>current==='drawing'?'':current)
  }
  function start(){
    if(own||busy||!data||data.mine==='triple')return
    held.current=false
    clearTimeout(hide.current)
    clearTimeout(timer.current)
    show('drawing')
    timer.current=setTimeout(()=>{
      held.current=true
      show('saving')
      send('triple')
    },HOLD)
  }
  const hold={
    onPointerDown:e=>{
      if(!e.isPrimary||e.button!==0)return
      e.currentTarget.setPointerCapture(e.pointerId)
      start()
    },
    onPointerUp:stop,onLostPointerCapture:stop,onPointerCancel:()=>{held.current=true;stop()},
    onContextMenu:e=>e.preventDefault(),
    onKeyDown:e=>{if(!e.repeat&&e.key===' ')start()},
    onKeyUp:stop,onBlur:stop
  }
  return <section aria-label="匿名拥抱"><div className="hug-actions">
    <strong>匿名关怀</strong>
    {data&&Object.entries(TYPES).map(([key,label])=><span className="hug-action" key={key}>
      {key==='hug'&&phase&&<Embrace done={phase==='done'}/>}
      <button
        {...(key==='hug'?hold:{})} className={key==='hug'?'hold-hug':''}
        disabled={busy||own||data.mine==='triple'}
        aria-pressed={data.mine===key||data.mine==='triple'}
        title={key==='hug'?(data.mine==='triple'?'三连已送出':'长按送出三连关怀'):label}
        aria-label={label+' '+(data.counts[key]||0)}
        onClick={()=>{
          if(data.mine==='triple')return
          if(key==='hug'&&held.current){held.current=false;return}
          stop();send(key)
        }}><DiscussionIcon name={key}/><span>{label}</span><b>{data.counts[key]||0}</b></button>
    </span>)}
    {data&&!own&&<small>{data.mine==='triple'?'已送出三连关怀，不可取消。':'单击任选一项，再点撤销。长按拥抱送出三连，送出后不可取消，首次为帖主增加 2 积分。'}</small>}
  </div>{error&&<p role="alert">{error}</p>}</section>
}
