import {Capacitor} from '@capacitor/core'
import {App} from '@capacitor/app'
import {Share} from '@capacitor/share'
import {Haptics} from '@capacitor/haptics'
import {StatusBar,Style} from '@capacitor/status-bar'
import {LocalNotifications} from '@capacitor/local-notifications'
const native=Capacitor.getPlatform()==='android'
if(native){
  App.addListener('backButton',({canGoBack})=>{
    const dialog=document.querySelector('dialog[open]')
    if(dialog){if(dialog.dispatchEvent(new Event('cancel',{cancelable:true})))dialog.close()}
    else if(document.activeElement?.matches('input,textarea'))document.activeElement.blur()
    else if(document.querySelector('.respond.expanded .fold'))document.querySelector('.respond.expanded .fold').click()
    else if(canGoBack)history.back()
    else if(!['/','/login'].includes(location.pathname))location.replace('/')
    else App.minimizeApp()
  })
  StatusBar.setOverlaysWebView({overlay:false}).catch(()=>{})
  const syncTheme=()=>StatusBar.setStyle({style:getComputedStyle(document.documentElement).colorScheme==='dark'?Style.Dark:Style.Light}).catch(()=>{})
  new MutationObserver(syncTheme).observe(document.documentElement,{attributeFilter:['data-theme','class']})
  syncTheme()
  document.addEventListener('click',e=>{
    if(e.target.closest('.phone-tabs a,.save,.send-line button'))Haptics.selectionChanged().catch(()=>{})
  })
}
export async function notifications(enable){
  if(!native)return false
  const permission=enable?await LocalNotifications.requestPermissions():await LocalNotifications.checkPermissions()
  return permission.display==='granted'
}
export async function notifyUnread(){
  if(native&&await notifications(false))await LocalNotifications.schedule({notifications:[{id:7,title:'Empathia',body:'你有新的未读消息'}]})
}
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
  if(native)return Share.share({url})
  if(navigator.share) await navigator.share({url})
  else await navigator.clipboard.writeText(url)
}
