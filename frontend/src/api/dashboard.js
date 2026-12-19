import request from './request'

export async function getSentimentTrend(sample='all') {
  // Fetch a larger window for compatibility with the older running API;
  // show only the latest 50 points, with an average of that same sample.
  const res = await request.get('/dashboard/sentiment-trend', { params: { limit: 200, sample } })
  const points = (res.data?.points || []).slice(-50)
  const avg = points.length ? Math.round(points.reduce((sum, p) => sum + Number(p.valence || 0), 0) / points.length * 100) / 100 : 0
  return { ...res, data: { ...res.data, points, avg } }
}

export function getTopicDistribution(sample='all') {
  return request.get('/dashboard/topic-distribution', {params:{sample}})
}

export function getPostStats(sample='all') {
  return request.get('/dashboard/post-stats', {params:{sample}})
}
