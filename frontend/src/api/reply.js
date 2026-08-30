import request from './request'

// 回复帖子（parentId 可选：楼中楼回复时传父回复id）
export function createReply(postId, content, parentId) {
  return request.post(`/reply/${postId}`, { content, parent_id: parentId || undefined })
}

// 帖子回复列表
export function listReplies(postId) {
  return request.get(`/reply/post/${postId}`)
}
