import { Navigate, Route, Routes } from 'react-router-dom'
import { Home } from './pages/Home'
import { Kiosk } from './pages/Kiosk'
import { Placeholder } from './pages/Placeholder'
import { restaurantNav, superadminNav } from './shells/nav'
import { Shell } from './shells/Shell'

export function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/app" element={<Shell groups={restaurantNav} variant="restaurant" />}>
        <Route index element={<Navigate to="dashboard" replace />} />
        <Route path="*" element={<Placeholder />} />
      </Route>
      <Route path="/admin" element={<Shell groups={superadminNav} variant="superadmin" />}>
        <Route index element={<Navigate to="dashboard" replace />} />
        <Route path="*" element={<Placeholder />} />
      </Route>
      <Route path="/kiosk/kds" element={<Kiosk />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
