import { StrictMode, Suspense, lazy } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import Layout from './components/Layout';
import RequireAuth, { PageLoader } from './components/RequireAuth';
import { AuthProvider } from './context/AuthContext';
import { CartProvider } from './context/CartContext';
import { ToastProvider } from './context/ToastContext';
import Home from './pages/Home';
import { loadSupportChat } from './supportChat';
import './styles.css';

// Everything beyond the home page is split into its own chunk and loaded on demand.
const Shop = lazy(() => import('./pages/Shop'));
const Product = lazy(() => import('./pages/Product'));
const Bag = lazy(() => import('./pages/Bag'));
const Checkout = lazy(() => import('./pages/Checkout'));
const Login = lazy(() => import('./pages/Login'));
const Register = lazy(() => import('./pages/Register'));
const Account = lazy(() => import('./pages/Account'));
const OrderDetail = lazy(() => import('./pages/OrderDetail'));
const Admin = lazy(() => import('./pages/admin/Admin'));
const AdminOrder = lazy(() => import('./pages/admin/AdminOrder'));
const NotFound = lazy(() => import('./pages/NotFound'));
const About = lazy(() => import('./pages/About'));
const WriteReview = lazy(() => import('./pages/WriteReview'));
const ForgotPassword = lazy(() => import('./pages/PasswordReset').then((m) => ({ default: m.ForgotPassword })));
const ResetPassword = lazy(() => import('./pages/PasswordReset').then((m) => ({ default: m.ResetPassword })));
const PrivacyPolicy = lazy(() => import('./pages/Policies').then((m) => ({ default: m.PrivacyPolicy })));
const RefundPolicy = lazy(() => import('./pages/Policies').then((m) => ({ default: m.RefundPolicy })));

loadSupportChat();

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <ToastProvider>
        <AuthProvider>
          <CartProvider>
            <Suspense fallback={<PageLoader />}>
              <Routes>
                <Route element={<Layout />}>
                  <Route index element={<Home />} />
                  <Route path="shop" element={<Shop />} />
                  <Route path="collections/:slug" element={<Shop />} />
                  <Route path="product/:slug" element={<Product />} />
                  <Route path="bag" element={<Bag />} />
                  <Route path="about" element={<About />} />
                  <Route path="privacy-policy" element={<PrivacyPolicy />} />
                  <Route path="refund-policy" element={<RefundPolicy />} />
                  <Route path="login" element={<Login />} />
                  <Route path="register" element={<Register />} />
                  <Route path="forgot-password" element={<ForgotPassword />} />
                  <Route path="reset-password" element={<ResetPassword />} />
                  <Route path="checkout" element={<RequireAuth><Checkout /></RequireAuth>} />
                  <Route path="account" element={<RequireAuth><Account /></RequireAuth>} />
                  <Route path="account/orders/:id" element={<RequireAuth><OrderDetail /></RequireAuth>} />
                  <Route path="review/:slug" element={<RequireAuth><WriteReview /></RequireAuth>} />
                  <Route path="admin" element={<RequireAuth role="admin"><Admin /></RequireAuth>} />
                  <Route path="admin/orders/:id" element={<RequireAuth role="admin"><AdminOrder /></RequireAuth>} />
                  <Route path="*" element={<NotFound />} />
                </Route>
              </Routes>
            </Suspense>
          </CartProvider>
        </AuthProvider>
      </ToastProvider>
    </BrowserRouter>
  </StrictMode>,
);
