const paths = {
  reply: 'M20 11a8 8 0 0 1-8 8H8l-5 3 1.5-6A8 8 0 1 1 20 11Z',
  warm: 'M12 20S3 15 3 8.5C3 3.5 9 2.5 12 7c3-4.5 9-3.5 9 1.5C21 15 12 20 12 20Z',
  helpful: 'M8 10 12 3c2 0 3 2 2 6h5a2 2 0 0 1 2 2l-2 8H8M3 10h5v10H3z',
  resonate: 'M3 8c3-5 6-5 9 0s6 5 9 0M3 16c3-5 6-5 9 0s6 5 9 0',
  bookmark: 'M6 3h12v18l-6-4-6 4z',
  flag: 'M5 22V3m0 1c5-4 9 4 14 0v11c-5 4-9-4-14 0',
  pin: 'm9 3 6 0-1 7 4 4v2H6v-2l4-4-1-7ZM12 16v6',
  adopt: 'M12 2l3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1z',
  trash: 'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
  attach: 'm9 14 6-6a3 3 0 0 1 4 4l-8 8a5 5 0 0 1-7-7l9-9a2 2 0 0 1 3 3l-8 8',
  send: 'm3 3 18 9-18 9 4-9-4-9ZM7 12h14',
  close: 'm6 6 12 12M6 18 18 6',
  down: 'm6 9 6 6 6-6',
  up: 'm6 15 6-6 6 6',
  hug: 'M3 11c0-5 5-7 9-2 4-5 9-3 9 2 0 4-4 7-9 10-5-3-9-6-9-10ZM3 13l5 2m13-2-5 2',
  listen: 'M5 11a7 7 0 1 1 14 0v4a3 3 0 0 1-3 3h-2M5 11H3v5h4v-5H5Zm14 0h2v5h-4v-5h2Z',
  encourage: 'm12 2 2.5 6.5L21 11l-6.5 2.5L12 20l-2.5-6.5L3 11l6.5-2.5L12 2Z',
  company: 'M3 19v-4a4 4 0 0 1 4-4h3a4 4 0 0 1 4 4v4M16 11a4 4 0 0 1 5 4v4M12 6a3 3 0 1 1-6 0 3 3 0 0 1 6 0Zm8 1a3 3 0 0 1-5 2',
}
export default function DiscussionIcon({name, filled=false}) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" fill={filled?'currentColor':'none'} stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]}/></svg>
}
export function DiscussionButton({icon,label,count,active,children,className='',...props}) {
  return <button type="button" className={'discussion-icon '+className} aria-label={label+(count!=null?' '+count:'')} title={label} aria-pressed={active} {...props}><DiscussionIcon name={icon} filled={active&&['warm','bookmark','adopt'].includes(icon)}/>{count!=null&&<span>{count}</span>}{children}</button>
}
