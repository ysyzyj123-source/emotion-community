// Keep the same two-level presentation as the public discussion, while
// preserving the actual author being replied to at any nesting depth.
export function groupDiscussion(items){
  const byId=new Map(items.map(r=>[r.reply_id,r]))
  const roots=new Map()
  function rootOf(id){
    const path=[], seen=new Set()
    let current=id
    while(!roots.has(current)&&!seen.has(current)){
      path.push(current);seen.add(current)
      const parent=byId.get(current)?.parent_id
      if(!byId.has(parent))break
      current=parent
    }
    const root=roots.get(current)??current
    path.forEach(item=>roots.set(item,root))
    return root
  }
  const groups=new Map()
  for(const row of items){
    const root=rootOf(row.reply_id)
    if(!groups.has(root))groups.set(root,{...byId.get(root),children:[]})
    if(root!==row.reply_id){
      const parent=byId.get(row.parent_id)
      groups.get(root).children.push({...row,reply_to_nickname:parent?.author_nickname||row.reply_to_nickname})
    }
  }
  const pinned=r=>Boolean(r.pinned||r.children.some(c=>c.pinned))
  const adopted=r=>Boolean(r.adopted||r.children.some(c=>c.adopted))
  return [...groups.values()].map(r=>({...r,children:r.children.sort((a,b)=>Number(Boolean(b.pinned))-Number(Boolean(a.pinned)))}))
    .sort((a,b)=>Number(pinned(b))-Number(pinned(a))||Number(adopted(b))-Number(adopted(a)))
}
