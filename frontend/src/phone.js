const viewport=window.visualViewport
function resize(){
  const keyboard=viewport && viewport.scale===1 ? Math.max(0,innerHeight-viewport.height-viewport.offsetTop) : 0
  document.documentElement.style.setProperty('--keyboard',keyboard+'px')
}
viewport?.addEventListener('resize',resize)
viewport?.addEventListener('scroll',resize)
resize()
export async function sharePost(id){
  const url='https://empathia.top/post/'+id
  if(navigator.share) await navigator.share({url})
  else await navigator.clipboard.writeText(url)
}
