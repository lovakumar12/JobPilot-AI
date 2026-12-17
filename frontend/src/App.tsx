import { useState } from "react";
import { AppShell, type ActivePage } from "./components/AppShell";
import { AuthProvider, useAuth } from "./hooks/useAuth";
import { ApiUsagePage } from "./pages/ApiUsagePage";
import { ApplicationHistoryPage } from "./pages/ApplicationHistoryPage";
import { ApplicationTrackerPage } from "./pages/ApplicationTrackerPage";
import { DashboardPage } from "./pages/DashboardPage";
import { JobDetailsPage } from "./pages/JobDetailsPage";
import { LoginPage } from "./pages/LoginPage";
import { NewSearchPage } from "./pages/NewSearchPage";
import { ResumeManagementPage } from "./pages/ResumeManagementPage";
import { SearchResultsPage } from "./pages/SearchResultsPage";
import { SecurityPage } from "./pages/SecurityPage";
import { SettingsPage } from "./pages/SettingsPage";

function AppContent() {
  const { isAuthenticated, isLoading } = useAuth();
  const [activePage, setActivePage] = useState<ActivePage>("dashboard");
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-slate-600 text-sm">
        Loading workspace...
      </div>
    );
  }

  if (!isAuthenticated) {
    return <LoginPage />;
  }

  function handleNavigate(page: ActivePage) {
    if (page !== "results") {
      setSelectedJobId(null);
    }
    setActivePage(page);
  }

  return (
    <AppShell activePage={activePage} onNavigate={handleNavigate}>
      {activePage === "vault" ? (
        <ResumeManagementPage />
      ) : activePage === "search" ? (
        <NewSearchPage onNavigate={handleNavigate} />
      ) : activePage === "tracker" ? (
        <ApplicationTrackerPage />
      ) : activePage === "history" ? (
        <ApplicationHistoryPage />
      ) : activePage === "usage" ? (
        <ApiUsagePage />
      ) : activePage === "settings" ? (
        <SettingsPage />
      ) : activePage === "security" ? (
        <SecurityPage />
      ) : activePage === "results" ? (
        selectedJobId ? (
          <JobDetailsPage
            jobId={selectedJobId}
            onBack={() => setSelectedJobId(null)}
          />
        ) : (
          <SearchResultsPage onSelectJob={setSelectedJobId} />
        )
      ) : (
        <DashboardPage onNavigate={handleNavigate} />
      )}
    </AppShell>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <AppContent />
    </AuthProvider>
  );
}
