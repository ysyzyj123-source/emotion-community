import React from 'react'
import mark from './assets/empathia-logo.png'
export function Brand(){
  return <span className="brand"><img src={mark} alt=""/>Empathia</span>
}
export function Welcome(){
  return <section className="welcome"><Brand/><h1>每一种情绪，<br/>都值得被听见。</h1><p>大学生情感互助社区</p></section>
}
export function Icon({to}){
  const paths={
    '/':'M3 10 12 3l9 7v10H15v-7H9v7H3Z',
    '/messages':'M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4',
    '/wellbeing':'M4 20 15 9M6 18C0 7 12 5 21 3c-1 12-4 19-15 15Z',
    '/support':'M12 21 4 13C-2 6 7 1 12 7c5-6 14-1 8 6Z',
    '/rewards/points':'M3 8h18v4H3zM5 12v9h14v-9M12 21V8C0 8 8-3 12 8c4-11 12 0 0 0',
    '/rewards/help':'M12 3l3 6 7 1-5 5 1 7-6-4-6 4 1-7-5-5 7-1Z',
    '/warning':'M12 3 2 20h20L12 3Zm0 6v5m0 3h.01',
    '/dashboard':'M3 3h8v8H3zM14 3h7v5h-7zM3 14h8v7H3zM14 11h7v10h-7z',
    '/trend':'M3 3v18h18M5 16l5-6 4 3 6-7',
    '/admin':'M3 4h18v16H3zM3 9h18M8 9v11',
    '/profile':'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21a8 7 0 0 1 16 0'
  }
  return <svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" strokeLinecap="round"><path d={paths[to]||'M3 4h18v13H9l-6 4Z M8 10h8'}/></svg>
}
