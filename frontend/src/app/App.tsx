import { QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { PageLoading } from "@/components/ui/feedback";
import { TooltipProvider } from "@/components/ui/menu";
import { Toaster } from "@/components/ui/toaster";
import { REVIEWER_ROLES } from "@/lib/auth";
import { AuthProvider } from "@/lib/AuthProvider";

import { AppShell } from "./AppShell";
import NotFound from "./NotFound";
import { ProtectedRoute } from "./ProtectedRoute";
import { createQueryClient } from "./queryClient";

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
const MarketPage = lazy(() => import("@/features/pricing/MarketPage"));
const RegulationsPage = lazy(() => import("@/features/knowledge/RegulationsPage"));
const CompanyMemoryPage = lazy(() => import("@/features/knowledge/CompanyMemoryPage"));
const MonitorPage = lazy(() => import("@/features/knowledge/MonitorPage"));
const AuditLogPage = lazy(() => import("@/features/admin/AuditLogPage"));
const UsersPage = lazy(() => import("@/features/admin/UsersPage"));
const SettingsPage = lazy(() => import("@/features/admin/SettingsPage"));
const SystemPage = lazy(() => import("@/features/admin/SystemPage"));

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
                <Route path="/change-password" element={<ProtectedRoute><ChangePasswordPage /></ProtectedRoute>} />
                <Route element={<ProtectedRoute><AppShell /></ProtectedRoute>}>
                  <Route index element={<DashboardPage />} />
                  <Route path="submit" element={<SubmitPage />} />
                  <Route path="submissions" element={<SubmissionsPage />} />
                  <Route path="submissions/:id" element={<SubmissionDetailPage />} />
                  <Route path="queue" element={<ProtectedRoute roles={REVIEWER_ROLES}><QueuePage /></ProtectedRoute>} />
                  <Route path="reports" element={<ProtectedRoute roles={REVIEWER_ROLES}><ReportsPage /></ProtectedRoute>} />
                  <Route path="pricing/check" element={<ProtectedRoute roles={REVIEWER_ROLES}><PricingCheckPage /></ProtectedRoute>} />
                  <Route path="pricing/market" element={<ProtectedRoute roles={REVIEWER_ROLES}><MarketPage /></ProtectedRoute>} />
                  <Route path="knowledge/regulations" element={<RegulationsPage />} />
                  <Route path="knowledge/company-memory" element={<CompanyMemoryPage />} />
                  <Route path="knowledge/monitor" element={<MonitorPage />} />
                  <Route path="admin/audit-log" element={<ProtectedRoute roles={REVIEWER_ROLES}><AuditLogPage /></ProtectedRoute>} />
                  <Route path="admin/users" element={<ProtectedRoute roles={ADMIN}><UsersPage /></ProtectedRoute>} />
                  <Route path="admin/settings" element={<ProtectedRoute roles={ADMIN}><SettingsPage /></ProtectedRoute>} />
                  <Route path="admin/system" element={<ProtectedRoute roles={ADMIN}><SystemPage /></ProtectedRoute>} />

                  {/* Addresses from before the redesign keep working. */}
                  <Route path="my-submissions" element={<Navigate to="/submissions" replace />} />
                  <Route path="review-queue" element={<Navigate to="/queue" replace />} />
                  <Route path="all-reviews" element={<Navigate to="/submissions?status=decided" replace />} />
                  <Route path="company-memory" element={<Navigate to="/knowledge/company-memory" replace />} />
                  <Route path="train-regulations" element={<Navigate to="/knowledge/regulations" replace />} />
                  <Route path="reg-monitor" element={<Navigate to="/knowledge/monitor" replace />} />
                  <Route path="revenue" element={<Navigate to="/pricing/check" replace />} />
                  <Route path="analytics" element={<Navigate to="/reports" replace />} />
                  <Route path="audit-log" element={<Navigate to="/admin/audit-log" replace />} />
                  <Route path="settings" element={<Navigate to="/admin/settings" replace />} />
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
