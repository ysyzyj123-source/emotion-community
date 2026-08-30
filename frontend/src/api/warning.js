import request from './request'

export function listWarnings(params) {
  return request.get('/warning/list', { params })
}

export function warningStats() {
  return request.get('/warning/stats')
}

export function getWarning(id) {
  return request.get(`/warning/${id}`)
}

export function updateWarningStatus(id, data) {
  return request.put(`/warning/${id}/status`, data)
}

export function submitFeedback(id, data) {
  return request.post(`/warning/${id}/feedback`, data)
}

export function trendRisk(days) {
  return request.get('/warning/trend/risk', { params: { days } })
}
export function trendTopic(days) {
  return request.get('/warning/trend/topic', { params: { days } })
}
export function highRiskTopic(days) {
  return request.get('/warning/trend/high-risk-topic', { params: { days } })
}
export function trendSummary(days) {
  return request.get('/warning/trend/summary', { params: { days } })
}
