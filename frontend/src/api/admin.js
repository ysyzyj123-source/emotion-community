import request from './request'

export const listAdminUsers = (params) => request.get('/admin/users', { params })
export const updateAdminUserStatus = (id, status) => request.put(`/admin/users/${id}/status`, { status })
export const listAuditPosts = (params) => request.get('/admin/posts/audit', { params })
export const updateAuditPostStatus = (id, status) => request.put(`/admin/posts/${id}/status`, { status })
export const getPointsConfig = () => request.get('/admin/config/points')
export const getAdminStats = () => request.get('/admin/stats/board')
