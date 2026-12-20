import { StrictMode, lazy, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClientProvider } from '@tanstack/react-query';
import { queryClient } from './queryClient';
import { Splash } from './Splash';
import { BrowserRouter, Route, Routes } from 'react-router';
import './i18n';
import './styles.css';
import { RequireSession } from './lib/RequireSession';
import { applyTheme, loadTheme } from './theme';

const App = lazy(() => import('./App').then((m) => ({ default: m.App })));
const IndustryPage = lazy(() =>
  import('./marketing/IndustryPage').then((m) => ({ default: m.IndustryPage })),
);
const PricingPage = lazy(() =>
  import('./marketing/PricingPage').then((m) => ({ default: m.PricingPage })),
);
const PrivacyPage = lazy(() =>
  import('./marketing/PrivacyPage').then((m) => ({ default: m.PrivacyPage })),
);
const TermsPage = lazy(() =>
  import('./marketing/TermsPage').then((m) => ({ default: m.TermsPage })),
);
const ContactPage = lazy(() =>
  import('./marketing/ContactPage').then((m) => ({ default: m.ContactPage })),
);
const ToolsPage = lazy(() =>
  import('./marketing/ToolsPage').then((m) => ({ default: m.ToolsPage })),
);
const HelpPage = lazy(() =>
  import('./marketing/HelpPage').then((m) => ({ default: m.HelpPage })),
);
const StatusPage = lazy(() =>
  import('./marketing/StatusPage').then((m) => ({ default: m.StatusPage })),
);

const NotFoundPage = lazy(() => import('./pages/NotFoundPage').then((m) => ({ default: m.NotFoundPage })));
const LoginPage = lazy(() => import('./pages/auth/LoginPage').then((m) => ({ default: m.LoginPage })));
const OnboardingPage = lazy(() =>
  import('./pages/auth/OnboardingPage').then((m) => ({ default: m.OnboardingPage })),
);
const HomePage = lazy(() => import('./pages/HomePage').then((m) => ({ default: m.HomePage })));
const ViewPage = lazy(() =>
  import('./renderer/ViewPage').then(async (m) => {
    const { AppShell } = await import('./renderer/AppShell');
    return { default: () => <AppShell><m.ViewPage /></AppShell> };
  }),
);

const OrderStatusPage = lazy(() => import('./kitchen/OrderStatusPage').then((m) => ({ default: m.OrderStatusPage })));
const CallPage = lazy(() => import('./renderer/CallPage').then((m) => ({ default: m.CallPage })));

const withShell = (load: () => Promise<{ default: () => React.ReactElement }>) => lazy(load);
const PosPage = withShell(() =>
  Promise.all([import('./pos/PosPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.PosPage /></s.AppShell>,
  })),
);
const ShiftClosePage = withShell(() =>
  Promise.all([import('./pos/ShiftClosePage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.ShiftClosePage /></s.AppShell>,
  })),
);

const KitchenPage = withShell(() =>
  Promise.all([import('./kitchen/KitchenPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.KitchenPage /></s.AppShell>,
  })),
);

const StockPage = withShell(() =>
  Promise.all([import('./stock/StockPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.StockPage /></s.AppShell>,
  })),
);
const CountPage = withShell(() =>
  Promise.all([import('./stock/CountPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.CountPage /></s.AppShell>,
  })),
);
const RecipesPage = withShell(() =>
  Promise.all([import('./recipes/RecipesPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.RecipesPage /></s.AppShell>,
  })),
);
const RecipePage = withShell(() =>
  Promise.all([import('./recipes/RecipePage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.RecipePage /></s.AppShell>,
  })),
);
const PurchasesPage = withShell(() =>
  Promise.all([import('./purchases/PurchasesPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.PurchasesPage /></s.AppShell>,
  })),
);
const NewPurchasePage = withShell(() =>
  Promise.all([import('./purchases/NewPurchasePage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.NewPurchasePage /></s.AppShell>,
  })),
);
const PurchasePage = withShell(() =>
  Promise.all([import('./purchases/PurchasePage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.PurchasePage /></s.AppShell>,
  })),
);
const TransfersPage = withShell(() =>
  Promise.all([import('./transfers/TransfersPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.TransfersPage /></s.AppShell>,
  })),
);
const NewTransferPage = withShell(() =>
  Promise.all([import('./transfers/NewTransferPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.NewTransferPage /></s.AppShell>,
  })),
);
const TransferPage = withShell(() =>
  Promise.all([import('./transfers/TransferPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.TransferPage /></s.AppShell>,
  })),
);
const BranchesPage = withShell(() =>
  Promise.all([import('./branches/BranchesPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.BranchesPage /></s.AppShell>,
  })),
);
const LoyaltyPage = withShell(() =>
  Promise.all([import('./loyalty/LoyaltyPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.LoyaltyPage /></s.AppShell>,
  })),
);
const ReorderPage = withShell(() =>
  Promise.all([import('./stock/ReorderPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.ReorderPage /></s.AppShell>,
  })),
);
const CatalogToolsPage = withShell(() =>
  Promise.all([import('./stock/CatalogToolsPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.CatalogToolsPage /></s.AppShell>,
  })),
);
const TablesPage = withShell(() =>
  Promise.all([import('./tables/TablesPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.TablesPage /></s.AppShell>,
  })),
);
const GiftCardsPage = withShell(() =>
  Promise.all([import('./gifts/GiftCardsPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.GiftCardsPage /></s.AppShell>,
  })),
);
const StorefrontSettingsPage = withShell(() =>
  Promise.all([import('./storefront/StorefrontSettingsPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.StorefrontSettingsPage /></s.AppShell>,
  })),
);
const PublicMenuPage = lazy(() =>
  import('./storefront/PublicMenuPage').then((m) => ({ default: m.PublicMenuPage })),
);
const TrackOrderPage = lazy(() =>
  import('./storefront/TrackOrderPage').then((m) => ({ default: m.TrackOrderPage })),
);
const PayAtTablePage = lazy(() =>
  import('./storefront/PayAtTablePage').then((m) => ({ default: m.PayAtTablePage })),
);
const BookPage = lazy(() =>
  import('./storefront/BookPage').then((m) => ({ default: m.BookPage })),
);
const CustomerAccountPage = lazy(() =>
  import('./storefront/CustomerAccountPage').then((m) => ({ default: m.CustomerAccountPage })),
);
const OnlineOrdersPage = withShell(() =>
  Promise.all([import('./storefront/OnlineOrdersPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.OnlineOrdersPage /></s.AppShell>,
  })),
);

const StatementPage = withShell(() =>
  Promise.all([import('./credit/StatementPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.StatementPage /></s.AppShell>,
  })),
);
const ExpensesPage = withShell(() =>
  Promise.all([import('./expenses/ExpensesPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.ExpensesPage /></s.AppShell>,
  })),
);
const ReportsPage = withShell(() =>
  Promise.all([import('./reports/ReportsPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.ReportsPage /></s.AppShell>,
  })),
);
const QuotesPage = withShell(() =>
  Promise.all([import('./quotes/QuotesPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.QuotesPage /></s.AppShell>,
  })),
);
const PublicQuotePage = lazy(() =>
  import('./quotes/PublicQuotePage').then((m) => ({ default: m.PublicQuotePage })),
);

const DesignerPage = withShell(() =>
  Promise.all([import('./designer/DesignerPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.DesignerPage /></s.AppShell>,
  })),
);


const DesignPage = lazy(() => import('./pages/DesignPage').then((m) => ({ default: m.DesignPage })));
const AdminOverviewPage = lazy(() =>
  import('./admin/AdminOverviewPage').then((m) => ({ default: m.AdminOverviewPage })),
);
const AdminTenantsPage = lazy(() =>
  import('./admin/AdminTenantsPage').then((m) => ({ default: m.AdminTenantsPage })),
);
const AdminPlansPage = lazy(() =>
  import('./admin/AdminPlansPage').then((m) => ({ default: m.AdminPlansPage })),
);
const AdminSupportPage = lazy(() =>
  import('./admin/AdminSupportPage').then((m) => ({ default: m.AdminSupportPage })),
);
const AdminAnnouncementsPage = lazy(() =>
  import('./admin/AdminAnnouncementsPage').then((m) => ({ default: m.AdminAnnouncementsPage })),
);
const AdminTemplatesPage = lazy(() =>
  import('./admin/AdminTemplatesPage').then((m) => ({ default: m.AdminTemplatesPage })),
);
const SubscriptionPage = withShell(() =>
  Promise.all([import('./billing/SubscriptionPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.SubscriptionPage /></s.AppShell>,
  })),
);
const DevicesPage = withShell(() =>
  Promise.all([import('./devices/DevicesPage'), import('./renderer/AppShell')]).then(([m, s]) => ({
    default: () => <s.AppShell><m.DevicesPage /></s.AppShell>,
  })),
);
const allowPublicDesign = import.meta.env.DEV || import.meta.env.VITE_DESIGN_GALLERY === '1';

applyTheme(loadTheme());

const root = document.getElementById('root');
if (root) {
  createRoot(root).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Suspense fallback={<Splash />}>
          <Routes>
            <Route path="/" element={<App />} />
            <Route path="/for/:slug" element={<IndustryPage />} />
            <Route path="/pricing" element={<PricingPage />} />
            <Route path="/privacy" element={<PrivacyPage />} />
            <Route path="/terms" element={<TermsPage />} />
            <Route path="/contact" element={<ContactPage />} />
            <Route path="/tools" element={<ToolsPage />} />
            <Route path="/help" element={<HelpPage />} />
            <Route path="/status" element={<StatusPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/s/:slug" element={<PublicMenuPage />} />
            <Route path="/s/:slug/orders/:orderNumber" element={<TrackOrderPage />} />
            <Route path="/s/:slug/table/:tableId/pay" element={<PayAtTablePage />} />
            <Route path="/s/:slug/book" element={<BookPage />} />
            <Route path="/s/:slug/account" element={<CustomerAccountPage />} />
            <Route path="/q/:token" element={<PublicQuotePage />} />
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
            <Route path="/designer" element={<RequireSession need="tenant"><DesignerPage /></RequireSession>} />
            <Route path="/pos" element={<RequireSession need="tenant"><PosPage /></RequireSession>} />
            <Route path="/pos/close" element={<RequireSession need="tenant"><ShiftClosePage /></RequireSession>} />
            <Route
              path="/app/:viewKey"
              element={
                <RequireSession need="tenant">
                  <ViewPage />
                </RequireSession>
              }
            />
            <Route path="/order-status" element={<RequireSession need="tenant"><OrderStatusPage /></RequireSession>} />
            <Route path="/kitchen" element={<RequireSession need="tenant"><KitchenPage /></RequireSession>} />
            <Route path="/stock" element={<RequireSession need="tenant"><StockPage /></RequireSession>} />
            <Route path="/stock/counts/:countId" element={<RequireSession need="tenant"><CountPage /></RequireSession>} />
            <Route path="/recipes" element={<RequireSession need="tenant"><RecipesPage /></RequireSession>} />
            <Route path="/recipes/:productId" element={<RequireSession need="tenant"><RecipePage /></RequireSession>} />
            <Route path="/purchases" element={<RequireSession need="tenant"><PurchasesPage /></RequireSession>} />
            <Route path="/purchases/new" element={<RequireSession need="tenant"><NewPurchasePage /></RequireSession>} />
            <Route path="/purchases/:orderId" element={<RequireSession need="tenant"><PurchasePage /></RequireSession>} />
            <Route path="/transfers" element={<RequireSession need="tenant"><TransfersPage /></RequireSession>} />
            <Route path="/transfers/new" element={<RequireSession need="tenant"><NewTransferPage /></RequireSession>} />
            <Route path="/transfers/:transferId" element={<RequireSession need="tenant"><TransferPage /></RequireSession>} />
            <Route path="/branches" element={<RequireSession need="tenant"><BranchesPage /></RequireSession>} />
            <Route path="/loyalty" element={<RequireSession need="tenant"><LoyaltyPage /></RequireSession>} />
            <Route path="/storefront" element={<RequireSession need="tenant"><StorefrontSettingsPage /></RequireSession>} />
            <Route path="/subscription" element={<RequireSession need="tenant"><SubscriptionPage /></RequireSession>} />
            <Route path="/settings/devices" element={<RequireSession need="tenant"><DevicesPage /></RequireSession>} />
            <Route path="/orders" element={<RequireSession need="tenant"><OnlineOrdersPage /></RequireSession>} />
            <Route path="/expenses" element={<RequireSession need="tenant"><ExpensesPage /></RequireSession>} />
            <Route path="/reports" element={<RequireSession need="tenant"><ReportsPage /></RequireSession>} />
            <Route path="/quotes" element={<RequireSession need="tenant"><QuotesPage /></RequireSession>} />
            <Route path="/gift-cards" element={<RequireSession need="tenant"><GiftCardsPage /></RequireSession>} />
            <Route path="/stock/reorder" element={<RequireSession need="tenant"><ReorderPage /></RequireSession>} />
            <Route path="/products/tools" element={<RequireSession need="tenant"><CatalogToolsPage /></RequireSession>} />
            <Route path="/tables" element={<RequireSession need="tenant"><TablesPage /></RequireSession>} />
            <Route path="/statement/:customerId" element={<RequireSession need="tenant"><StatementPage /></RequireSession>} />
            <Route path="/call/:viewKey" element={<RequireSession need="tenant"><CallPage /></RequireSession>} />
            <Route path="/app/:viewKey/:recordId" element={<RequireSession need="tenant"><ViewPage /></RequireSession>} />
            <Route path="/admin" element={<RequireSession need="platform_admin"><AdminOverviewPage /></RequireSession>} />
            <Route path="/admin/tenants" element={<RequireSession need="platform_admin"><AdminTenantsPage /></RequireSession>} />
            <Route path="/admin/plans" element={<RequireSession need="platform_admin"><AdminPlansPage /></RequireSession>} />
            <Route path="/admin/support" element={<RequireSession need="platform_admin"><AdminSupportPage /></RequireSession>} />
            <Route path="/admin/announcements" element={<RequireSession need="platform_admin"><AdminAnnouncementsPage /></RequireSession>} />
            <Route path="/admin/templates" element={<RequireSession need="platform_admin"><AdminTemplatesPage /></RequireSession>} />
            <Route
              path="/_design"
              element={
                allowPublicDesign ? (
                  <DesignPage />
                ) : (
                  <RequireSession need="platform_admin">
                    <DesignPage />
                  </RequireSession>
                )
              }
            />
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
      </QueryClientProvider>
    </StrictMode>,
  );
}
