import { createBrowserRouter, Navigate } from 'react-router-dom'
import App from '../App'
import Login from '../pages/Login'
import Register from '../pages/Register'
import PostList from '../pages/PostList'
import PostDetail from '../pages/PostDetail'
import CreatePost from '../pages/CreatePost'
import Profile from '../pages/Profile'
import Wellbeing from '../pages/Wellbeing'
import SupportCenter from '../pages/SupportCenter'
import Rewards from '../pages/Rewards'
import Resonance from '../pages/Resonance'
import WarningBoard from '../pages/WarningBoard'
import TrendAnalysis from '../pages/TrendAnalysis'
import Dashboard from '../pages/Dashboard'
import AdminPanel from '../pages/AdminPanel'
import RequireAuth from '../components/RequireAuth'
import { getAuth } from '../store/auth'

function DashboardRoute(){
  return getAuth()?.role==='admin'?<Navigate to="/admin" replace/>:<Dashboard/>
}

function ProfileRoute(){
  return getAuth()?.role==='admin'?<Navigate to="/admin" replace/>:<Profile/>
}

const router = createBrowserRouter([
  {
    path: '/login',
    element: <Login />,
  },
  {
    path: '/register',
    element: <Register />,
  },
  {
    path: '/',
    element: (
      <RequireAuth>
        <App />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <PostList /> },
      { path: 'post/:id', element: <PostDetail /> },
      { path: 'post/new', element: <RequireAuth roles={['student']}><CreatePost /></RequireAuth> },
      { path: 'profile', element: <ProfileRoute /> },
      { path: 'support', element: <RequireAuth roles={['student','teacher']}><SupportCenter /></RequireAuth> },
      { path: 'wellbeing', element: <RequireAuth roles={['student']}><Wellbeing /></RequireAuth> },
      { path: 'resonance', element: <RequireAuth roles={['student']}><Resonance /></RequireAuth> },
      { path: 'rewards/points', element: <RequireAuth roles={['student']}><Rewards key="points" currency="points" /></RequireAuth> },
      { path: 'rewards/help', element: <RequireAuth roles={['student']}><Rewards key="help" currency="help" /></RequireAuth> },
      { path: 'warning', element: <RequireAuth roles={['teacher']}><WarningBoard /></RequireAuth> },
      { path: 'trend', element: <RequireAuth roles={['teacher']}><TrendAnalysis /></RequireAuth> },
      { path: 'dashboard', element: <RequireAuth roles={['teacher', 'admin']}><DashboardRoute /></RequireAuth> },
      { path: 'admin', element: <RequireAuth roles={['admin']}><AdminPanel /></RequireAuth> },
    ],
  },
])

export default router
