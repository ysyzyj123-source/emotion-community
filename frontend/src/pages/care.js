export function day(value){
  return new Date(new Date(value).getTime()+28800000).toISOString().slice(0,10)
}
export function summary(cases,bookings,now){
  const pending=cases.filter(c=>c.status==='pending'&&c.origin==='request')
  const ratings=cases.filter(c=>c.status==='closed'&&c.rating!=null)
  return {pending,late:pending.filter(c=>now-Date.parse(c.created)>=86400000),
    unread:cases.filter(c=>c.status==='active'&&c.unread),
    requests:bookings.filter(b=>b.status==='pending'),
    today:bookings.filter(b=>b.status==='confirmed'&&day(b.starts_at)===day(now)),
    closed:cases.filter(c=>c.status==='closed').length,count:ratings.length,
    average:ratings.length?(ratings.reduce((s,c)=>s+Number(c.rating),0)/ratings.length).toFixed(1):null}
}

export function messageSender(message, conversation, auth) {
  if (message.sender === auth?.role) {
    const name = auth.name || (message.sender === 'teacher' ? conversation.teacher : conversation.student)
    return name ? name + '（我）' : '我'
  }
  return message.sender === 'teacher' ? conversation.teacher : conversation.student
}
