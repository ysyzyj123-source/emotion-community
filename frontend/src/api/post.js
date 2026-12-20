import request from './request'

const lastWarm = new Map()
export function warmModels(action) {
  const now = Date.now()
  if (now - (lastWarm.get(action) || 0) < 30000) return
  lastWarm.set(action, now)
  request.post('/post/warm/' + action, {}, {timeout: 3000}).catch(() => lastWarm.delete(action))
}

// 发帖
export function createPost(data,onUploadProgress) {
  return request.post('/post', data, { timeout: 180000,onUploadProgress })
}

// 帖子列表（支持板块/分页）
export function listPosts(params) {
  return request.get('/post/list', { params })
}

// 帖子详情
export function getPost(id) {
  return request.get(`/post/${id}`)
}

// 板块列表
export function listCategories() {
  return request.get('/post/categories')
}

export function searchPosts(params) {
  return request.get('/search/posts', {params, timeout: 70000})
}
