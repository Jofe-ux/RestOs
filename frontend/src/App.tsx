import { Navigate, Route, Routes } from 'react-router-dom'
import { AcceptInvitation } from './auth/AcceptInvitation'
import { AppHome } from './auth/AppHome'
import { Login } from './auth/Login'
import { ForgotPassword, ResetPassword } from './auth/Password'
import { RequireRestaurant } from './auth/RequireRestaurant'
import { Security } from './auth/Security'
import { SelectRestaurant } from './auth/SelectRestaurant'
import { Terminal } from './auth/Terminal'
import { Home } from './pages/Home'
import { Kiosk } from './pages/Kiosk'
import { Placeholder } from './pages/Placeholder'
import { Users } from './pages/Users'
import { restaurantNav, superadminNav } from './shells/nav'
import { Shell } from './shells/Shell'

export function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/ingresar" element={<Login />} />
      <Route path="/ingresar/restaurante" element={<SelectRestaurant />} />
      <Route path="/invitacion" element={<AcceptInvitation />} />
      <Route path="/terminal" element={<Terminal />} />
      <Route path="/recuperar" element={<ForgotPassword />} />
      <Route path="/restablecer" element={<ResetPassword />} />
      <Route path="/seguridad" element={<Security />} />
      <Route
        path="/app"
        element={
          <RequireRestaurant>
            <Shell groups={restaurantNav} variant="restaurant" />
          </RequireRestaurant>
        }
      >
        <Route index element={<AppHome />} />
        <Route path="users" element={<Users />} />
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
