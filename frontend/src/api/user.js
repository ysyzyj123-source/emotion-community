import request from './request'

// 当前用户信息（积分/等级）
export function getProfile() {
  return request.get('/user/profile')
}

// 积分明细
export function getPointRecords() {
  return request.get('/user/points/records')
}

export const renameProfile = nickname => request.put('/user/profile', {nickname})
export const getActivity = (kind, page) => request.get('/user/activity/' + kind, {params:{page}})
export const getUnread = () => request.get('/user/unread')
export const markRead = data => request.put('/user/messages/read', data)
export const collectPost = (id, active) => request({url:'/user/collect/'+id, method:active?'put':'delete'})
export const reactToReply = (id, action, active) => request({url:'/reply/'+id+'/'+action, method:active?'put':'delete'})
