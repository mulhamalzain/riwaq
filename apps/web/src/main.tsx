import { StrictMode, lazy, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Route, Routes } from 'react-router';
import './i18n';
import './styles.css';
import { App } from './App';
import { applyTheme, loadTheme } from './theme';

// Component gallery: development builds only until M2 adds the platform_admin guard.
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
            {DesignPage ? <Route path="/_design" element={<DesignPage />} /> : null}
          </Routes>
        </Suspense>
      </BrowserRouter>
    </StrictMode>,
  );
}
