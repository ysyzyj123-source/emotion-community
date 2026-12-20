import React from 'react'
import ReactDOM from 'react-dom/client'
import { RouterProvider } from 'react-router-dom'
import router from './router'
import './assets/main.css'
import './assets/grove.css'
import './assets/polish.css'
import './assets/mobile.css'
import './phone.js'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <RouterProvider router={router} />
  </React.StrictMode>,
)


import './assets/platform.css'
