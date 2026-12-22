import {clearAuth} from '../store/auth'
import axios from 'axios'
import {Capacitor,CapacitorHttp} from '@capacitor/core'

async function androidRequest(config){
  const url=axios.getUri(config)
  if(new URL(url).origin!=='https://empathia.top')throw Error('无效的服务地址')
  const binary=config.responseType==='blob'
  const options={url,method:config.method.toUpperCase(),headers:config.headers.toJSON(),
    connectTimeout:10000,readTimeout:config.timeout,responseType:binary?'blob':'json',disableRedirects:true}
  if(config.data instanceof FormData){
    options.headers={...config.headers.toJSON(),'Content-Type':'multipart/form-data'}
    options.dataType='formData'
    options.data=await Promise.all(Array.from(config.data,async ([key,value])=>{
      if(typeof value==='string')return {key,value,type:'string'}
      const base64=await new Promise((resolve,reject)=>{
        const reader=new FileReader()
        reader.onload=()=>resolve(reader.result.split(',')[1])
        reader.onerror=()=>reject(reader.error)
        reader.readAsDataURL(value)
      })
      return {key,type:'base64File',fileName:value.name.replace(/["\r\n]/g,'_'),
        contentType:value.type||'application/octet-stream',value:base64}
    }))
  }else if(config.data!=null)options.data=typeof config.data==='string'?JSON.parse(config.data):config.data
  const r=await CapacitorHttp.request(options)
  const response={...r,config,statusText:String(r.status)}
  if(r.status<200||r.status>=300)throw new axios.AxiosError('HTTP '+r.status,'ERR_BAD_RESPONSE',config,null,response)
  if(binary){
    const raw=atob(r.data)
    const bytes=new Uint8Array(raw.length)
    for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i)
    response.data=new Blob([bytes],{type:r.headers['Content-Type']||r.headers['content-type']||'application/octet-stream'})
  }
  return response
}

// 统一 axios 实例：后端通过 Vite 代理转发
const request = axios.create({
  baseURL: '/api',
  ...(Capacitor.getPlatform()==='android'?{baseURL:'https://empathia.top/api',adapter:androidRequest}:{}),
  timeout: 10000,
})

// 请求拦截：附上 JWT
request.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// 响应拦截：统一解包 code/msg
request.interceptors.response.use(
  (resp) => resp.data,
  (err) => {
    if (err.response?.status===401 && err.config?.headers?.Authorization &&
        err.config.headers.Authorization==='Bearer '+localStorage.getItem('token') &&
        location.pathname!=='/login') {
      clearAuth()
      location.replace('/login')
    }
    return Promise.reject(err)
  },
)

export default request
