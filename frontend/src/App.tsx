import { Navigate, Route, Routes } from 'react-router-dom'
import { Accounts } from './admin/Accounts'
import { Audit } from './admin/Audit'
import { Collections, SubscriptionPage } from './admin/Collections'
import { AdminHome } from './admin/Home'
import { Plans } from './admin/Plans'
import { PlatformLogin, RequireStaff } from './admin/session'
import { Onboarding, TenantPage, Tenants } from './admin/Tenants'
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
import { Notifications } from './pages/Notifications'
import { Placeholder } from './pages/Placeholder'
import { Settings } from './pages/Settings'
import { MySubscription } from './pages/Subscription'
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
        <Route path="notifications" element={<Notifications />} />
        <Route path="subscription" element={<MySubscription />} />
        <Route path="settings" element={<Settings />} />
        <Route path="*" element={<Placeholder />} />
      </Route>
      <Route path="/admin/ingresar" element={<PlatformLogin />} />
      <Route
        path="/admin"
        element={
          <RequireStaff>
            <Shell groups={superadminNav} variant="superadmin" />
          </RequireStaff>
        }
      >
        <Route index element={<AdminHome />} />
        <Route path="clients" element={<Tenants />} />
        <Route path="clients/:id" element={<TenantPage />} />
        <Route path="onboarding" element={<Onboarding />} />
        <Route path="collections" element={<Collections />} />
        <Route path="collections/:id" element={<SubscriptionPage />} />
        <Route path="plans" element={<Plans />} />
        <Route path="audit" element={<Audit />} />
        <Route path="accounts" element={<Accounts />} />
        <Route path="*" element={<AdminHome />} />
      </Route>
      <Route path="/kiosk/kds" element={<Kiosk />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
