import { StrictMode, lazy, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Route, Routes } from 'react-router';
import './i18n';
import './styles.css';
import { App } from './App';
import { RequireSession } from './lib/RequireSession';
import { applyTheme, loadTheme } from './theme';

const LoginPage = lazy(() => import('./pages/auth/LoginPage').then((m) => ({ default: m.LoginPage })));
const OnboardingPage = lazy(() =>
  import('./pages/auth/OnboardingPage').then((m) => ({ default: m.OnboardingPage })),
);
const HomePage = lazy(() => import('./pages/HomePage').then((m) => ({ default: m.HomePage })));

// Component gallery: development builds only until the platform admin area (M16) guards it.
const DesignPage = import.meta.env.DEV
  ? lazy(() => import('./pages/DesignPage').then((m) => ({ default: m.DesignPage })))
  : null;

applyTheme(loadTheme());

const root = document.getElementById('root');
if (root) {
  createRoot(root).render(
    <StrictMode>
      <BrowserRouter>
        <Suspense>
          <Routes>
            <Route path="/" element={<App />} />
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/onboarding"
              element={
                <RequireSession need="user">
                  <OnboardingPage />
                </RequireSession>
              }
            />
            <Route
              path="/home"
              element={
                <RequireSession need="tenant">
                  <HomePage />
                </RequireSession>
              }
            />
            {DesignPage ? <Route path="/_design" element={<DesignPage />} /> : null}
          </Routes>
        </Suspense>
      </BrowserRouter>
    </StrictMode>,
  );
}
