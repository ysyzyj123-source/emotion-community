import request from './request'

// 回复帖子（parentId 可选：楼中楼回复时传父回复id）
export function createReply(postId, content, parentId, media = [], confirmation) {
  return request.post(`/reply/${postId}`, { content, parent_id: parentId || undefined, media, confirmation }, {timeout: 160000})
}

// 帖子回复列表
export function listReplies(postId) {
  return request.get(`/reply/post/${postId}`)
}

// 删除评论
export function pinReply(replyId, pinned) {
  const url = `/reply/${replyId}/pin`
  return pinned ? request.put(url) : request.delete(url)
}

export function deleteReply(replyId) {
  return request.delete(`/reply/${replyId}`)
}
