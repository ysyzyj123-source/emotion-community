import { createBrowserRouter, Navigate } from 'react-router-dom'
import {useRouteError, Link} from 'react-router-dom'
import '../assets/refine.css'
function Failure(){
  const error=useRouteError()
  return <main className="safe-error"><h2>{error?.status===404?'找不到这个页面':'页面暂时无法显示'}</h2><button onClick={()=>location.reload()}>重新加载</button> <Link to="/">回到首页</Link></main>
}
import App from '../App'
import Login from '../pages/Login'
import TeacherApplication from '../pages/TeacherApplication'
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
    errorElement:<Failure/>, element: <Login />,
  },
  {
    path: '/teacher-application',
    errorElement:<Failure/>, element: <TeacherApplication/>,
  },
  {
    path: '/register',
    errorElement:<Failure/>, element: <Register />,
  },
  {
    path: '/',
    errorElement:<Failure/>,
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
