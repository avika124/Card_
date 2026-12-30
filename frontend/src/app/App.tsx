import { QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { PageLoading } from "@/components/ui/feedback";
import { TooltipProvider } from "@/components/ui/menu";
import { Toaster } from "@/components/ui/toaster";
import { REVIEWER_ROLES } from "@/lib/auth";
import { AuthProvider } from "@/lib/AuthProvider";

import { AppShell } from "./AppShell";
import { LIBRARY_TABS, SETTINGS_TABS } from "./nav";
import NotFound from "./NotFound";
import { ProtectedRoute } from "./ProtectedRoute";
import { createQueryClient } from "./queryClient";
import { FirstTab, SectionTabs } from "./SectionTabs";

// Each page is loaded when it is first opened, so sign-in stays fast.
const LoginPage = lazy(() => import("@/features/auth/LoginPage"));
const ChangePasswordPage = lazy(() => import("@/features/auth/ChangePasswordPage"));
const DashboardPage = lazy(() => import("@/features/dashboard/DashboardPage"));
const SubmitPage = lazy(() => import("@/features/submissions/SubmitPage"));
const QueuePage = lazy(() => import("@/features/submissions/QueuePage"));
const SubmissionsPage = lazy(() => import("@/features/submissions/SubmissionsPage"));
const SubmissionDetailPage = lazy(() => import("@/features/submissions/SubmissionDetailPage"));
const ReportsPage = lazy(() => import("@/features/reports/ReportsPage"));
const PricingCheckPage = lazy(() => import("@/features/pricing/PricingCheckPage"));
const IndustryPricingPage = lazy(() => import("@/features/market/IndustryPricingPage"));
const IndustryWordingPage = lazy(() => import("@/features/market/IndustryWordingPage"));
const WordingDetailPage = lazy(() => import("@/features/market/WordingDetailPage"));
const SourcesPage = lazy(() => import("@/features/market/SourcesPage"));
const OffersPage = lazy(() => import("@/features/offers/OffersPage"));
const OfferBuilderPage = lazy(() => import("@/features/offers/OfferBuilderPage"));
const TemplatePage = lazy(() => import("@/features/offers/TemplatePage"));
const RegulationsPage = lazy(() => import("@/features/knowledge/RegulationsPage"));
const CompanyMemoryPage = lazy(() => import("@/features/knowledge/CompanyMemoryPage"));
const MonitorPage = lazy(() => import("@/features/knowledge/MonitorPage"));
const AuditLogPage = lazy(() => import("@/features/admin/AuditLogPage"));
const UsersPage = lazy(() => import("@/features/admin/UsersPage"));
const SettingsPage = lazy(() => import("@/features/admin/SettingsPage"));
const SystemPage = lazy(() => import("@/features/admin/SystemPage"));
const AccuracyPage = lazy(() => import("@/features/admin/AccuracyPage"));
const SecurityPage = lazy(() => import("@/features/admin/SecurityPage"));
const SsoReturnPage = lazy(() => import("@/features/auth/SsoReturnPage"));

const ADMIN = ["admin"] as const;

const queryClient = createQueryClient();

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <TooltipProvider delayDuration={200}>
            <Suspense fallback={<PageLoading />}>
              <Routes>
                <Route path="/login" element={<LoginPage />} />
                <Route path="/sso" element={<SsoReturnPage />} />
                <Route path="/change-password" element={<ProtectedRoute><ChangePasswordPage /></ProtectedRoute>} />
                <Route element={<ProtectedRoute><AppShell /></ProtectedRoute>}>
                  <Route index element={<DashboardPage />} />
                  <Route path="submit" element={<SubmitPage />} />
                  <Route path="submissions" element={<SubmissionsPage />} />
                  <Route path="submissions/:id" element={<SubmissionDetailPage />} />
                  <Route path="queue" element={<ProtectedRoute roles={REVIEWER_ROLES}><QueuePage /></ProtectedRoute>} />
                  <Route path="queue/:id" element={<ProtectedRoute roles={REVIEWER_ROLES}><QueuePage /></ProtectedRoute>} />
                  <Route path="reports" element={<ProtectedRoute roles={REVIEWER_ROLES}><ReportsPage /></ProtectedRoute>} />
                  <Route path="pricing/check" element={<ProtectedRoute roles={REVIEWER_ROLES}><PricingCheckPage /></ProtectedRoute>} />
                  <Route path="offers" element={<OffersPage />} />
                  <Route path="offers/template" element={<TemplatePage />} />
                  <Route path="offers/:id" element={<OfferBuilderPage />} />
                  <Route path="market/pricing" element={<IndustryPricingPage />} />
                  <Route path="market/wording" element={<IndustryWordingPage />} />
                  <Route path="market/wording/:type" element={<WordingDetailPage />} />
                  <Route path="library" element={<SectionTabs title="Library" tabs={LIBRARY_TABS} />}>
                    <Route index element={<FirstTab tabs={LIBRARY_TABS} />} />
                    <Route path="regulations" element={<RegulationsPage />} />
                    <Route path="company-memory" element={<CompanyMemoryPage />} />
                    <Route path="monitor" element={<MonitorPage />} />
                  </Route>
                  <Route path="settings" element={<ProtectedRoute roles={REVIEWER_ROLES}><SectionTabs title="Settings" tabs={SETTINGS_TABS} /></ProtectedRoute>}>
                    <Route index element={<FirstTab tabs={SETTINGS_TABS} />} />
                    <Route path="people" element={<ProtectedRoute roles={ADMIN}><UsersPage /></ProtectedRoute>} />
                    <Route path="organisation" element={<ProtectedRoute roles={ADMIN}><SettingsPage /></ProtectedRoute>} />
                    <Route path="security" element={<ProtectedRoute roles={ADMIN}><SecurityPage /></ProtectedRoute>} />
                    <Route path="market-sources" element={<ProtectedRoute roles={ADMIN}><SourcesPage /></ProtectedRoute>} />
                    <Route path="system" element={<ProtectedRoute roles={ADMIN}><SystemPage /></ProtectedRoute>} />
                    <Route path="audit-log" element={<AuditLogPage />} />
                    <Route path="accuracy" element={<AccuracyPage />} />
                  </Route>

                  {/* Earlier addresses keep working. */}
                  <Route path="knowledge/regulations" element={<Navigate to="/library/regulations" replace />} />
                  <Route path="knowledge/company-memory" element={<Navigate to="/library/company-memory" replace />} />
                  <Route path="knowledge/monitor" element={<Navigate to="/library/monitor" replace />} />
                  <Route path="admin/audit-log" element={<Navigate to="/settings/audit-log" replace />} />
                  <Route path="admin/users" element={<Navigate to="/settings/people" replace />} />
                  <Route path="admin/settings" element={<Navigate to="/settings/organisation" replace />} />
                  <Route path="admin/system" element={<Navigate to="/settings/system" replace />} />
                  <Route path="my-submissions" element={<Navigate to="/submissions" replace />} />
                  <Route path="review-queue" element={<Navigate to="/queue" replace />} />
                  <Route path="all-reviews" element={<Navigate to="/submissions?status=decided" replace />} />
                  <Route path="company-memory" element={<Navigate to="/library/company-memory" replace />} />
                  <Route path="train-regulations" element={<Navigate to="/library/regulations" replace />} />
                  <Route path="reg-monitor" element={<Navigate to="/library/monitor" replace />} />
                  <Route path="revenue" element={<Navigate to="/pricing/check" replace />} />
                  <Route path="pricing/market" element={<Navigate to="/market/pricing" replace />} />
                  <Route path="analytics" element={<Navigate to="/reports" replace />} />
                  <Route path="audit-log" element={<Navigate to="/settings/audit-log" replace />} />
                  <Route path="*" element={<NotFound />} />
                </Route>
              </Routes>
            </Suspense>
            <Toaster />
          </TooltipProvider>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
