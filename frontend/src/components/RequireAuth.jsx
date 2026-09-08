import { Navigate } from 'react-router-dom'
import { getAuth, isLoggedIn } from '../store/auth'

// 未登录则重定向到登录页
export default function RequireAuth({ children, roles }) {
  if (!isLoggedIn()) {
    return <Navigate to="/login" replace />
  }
  const auth = getAuth()
  if (roles && !roles.includes(auth?.role)) {
    return <Navigate to="/" replace />
  }
  return children
}
