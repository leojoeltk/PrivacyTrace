import React from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell';
import { LoadingSkeleton } from './components/ui/StateViews';
import { useAuth } from './contexts/AuthContext';
import { AlertsPage } from './pages/AlertsPage';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { DashboardPage } from './pages/DashboardPage';
import { DataFlowsPage } from './pages/DataFlowsPage';
import { ForgotPasswordPage } from './pages/ForgotPasswordPage';
import { InvestigationPage } from './pages/InvestigationPage';
import { LoginPage } from './pages/LoginPage';
import { OrganisationsPage } from './pages/OrganisationsPage';
import { RecipientDetailPage } from './pages/RecipientDetailPage';
import { RecipientEvidencePage } from './pages/RecipientEvidencePage';
import { RecipientGraphPage } from './pages/RecipientGraphPage';
import { RecipientHistoryPage } from './pages/RecipientHistoryPage';
import { RecipientsOverviewPage } from './pages/RecipientsOverviewPage';
import { RegisterPage } from './pages/RegisterPage';
import { RequestExplorerPage } from './pages/RequestExplorerPage';
import { ResetPasswordPage } from './pages/ResetPasswordPage';
import { SettingsPage } from './pages/SettingsPage';
import { TrackersPage } from './pages/TrackersPage';
import { WebsitesPage } from './pages/WebsitesPage';
import { ConsentManagementPage } from './pages/privacyRights/ConsentManagementPage';
import { CreateRequestPage } from './pages/privacyRights/CreateRequestPage';
import { DeletionVerificationPage } from './pages/privacyRights/DeletionVerificationPage';
import { EvidenceVaultPage } from './pages/privacyRights/EvidenceVaultPage';
import { FollowUpCentrePage } from './pages/privacyRights/FollowUpCentrePage';
import { OrgInvestigationPage } from './pages/privacyRights/OrgInvestigationPage';
import { PrivacyOrgsPage } from './pages/privacyRights/PrivacyOrgsPage';
import { PrivacyRightsOverviewPage } from './pages/privacyRights/PrivacyRightsOverviewPage';
import { PrivacySettingsPage } from './pages/privacyRights/PrivacySettingsPage';
import { RecipientRegistryPage } from './pages/privacyRights/RecipientRegistryPage';
import { RequestDetailPage } from './pages/privacyRights/RequestDetailPage';
import { RequestsListPage } from './pages/privacyRights/RequestsListPage';

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isAuthenticated, isLoading } = useAuth();
  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-canvas p-8">
        <div className="w-full max-w-md">
          <LoadingSkeleton rows={4} />
        </div>
      </div>
    );
  }
  return isAuthenticated ? <>{children}</> : <Navigate to="/login" replace />;
};

export const App: React.FC = () => (
  <Routes>
    <Route path="/login" element={<LoginPage />} />
    <Route path="/register" element={<RegisterPage />} />
    <Route path="/forgot-password" element={<ForgotPasswordPage />} />
    <Route path="/reset-password" element={<ResetPasswordPage />} />
    <Route
      element={
        <ProtectedRoute>
          <AppShell />
        </ProtectedRoute>
      }
    >
      <Route path="/" element={<DashboardPage />} />
      <Route path="/websites" element={<WebsitesPage />} />
      <Route path="/visits/:visitId" element={<InvestigationPage />} />
      <Route path="/recipients" element={<RecipientsOverviewPage />} />
      <Route path="/recipients/requests" element={<RequestExplorerPage />} />
      <Route path="/recipients/domains/:domain" element={<RecipientDetailPage />} />
      <Route path="/recipients/organisations" element={<OrganisationsPage />} />
      <Route path="/recipients/organisations/:orgId" element={<OrganisationsPage />} />
      <Route path="/recipients/evidence" element={<RecipientEvidencePage />} />
      <Route path="/recipients/graph" element={<RecipientGraphPage />} />
      <Route path="/recipients/history" element={<RecipientHistoryPage />} />
      <Route path="/privacy-rights" element={<PrivacyRightsOverviewPage />} />
      <Route path="/privacy-rights/organisations" element={<PrivacyOrgsPage />} />
      <Route path="/privacy-rights/organisations/:orgId" element={<OrgInvestigationPage />} />
      <Route path="/privacy-rights/recipients" element={<RecipientRegistryPage />} />
      <Route path="/privacy-rights/consents" element={<ConsentManagementPage />} />
      <Route path="/privacy-rights/requests/new" element={<CreateRequestPage />} />
      <Route path="/privacy-rights/requests" element={<RequestsListPage />} />
      <Route path="/privacy-rights/requests/:id" element={<RequestDetailPage />} />
      <Route path="/privacy-rights/verifications" element={<DeletionVerificationPage />} />
      <Route path="/privacy-rights/vault" element={<EvidenceVaultPage />} />
      <Route path="/privacy-rights/follow-ups" element={<FollowUpCentrePage />} />
      <Route path="/privacy-rights/settings" element={<PrivacySettingsPage />} />
      <Route path="/trackers" element={<TrackersPage />} />
      <Route path="/data-flows" element={<DataFlowsPage />} />
      <Route path="/analytics" element={<AnalyticsPage />} />
      <Route path="/alerts" element={<AlertsPage />} />
      <Route path="/settings" element={<SettingsPage />} />
    </Route>
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes>
);

export default App;
