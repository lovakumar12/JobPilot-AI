import { useState, type ReactNode } from "react";
import {
  Activity,
  Briefcase,
  ClipboardList,
  DollarSign,
  FileText,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  Settings,
  Shield,
  X,
} from "lucide-react";
import { useAuth } from "../hooks/useAuth";

export type ActivePage =
  | "dashboard"
  | "search"
  | "results"
  | "vault"
  | "tracker"
  | "history"
  | "usage"
  | "settings"
  | "security";

interface NavItem {
  label: string;
  page: ActivePage;
  icon: typeof LayoutDashboard;
}

const NAV_ITEMS: NavItem[] = [
  { label: "Dashboard", page: "dashboard", icon: LayoutDashboard },
  { label: "New Job Search", page: "search", icon: Search },
  { label: "Search Results", page: "results", icon: Briefcase },
  { label: "Resume & Vault", page: "vault", icon: FileText },
  { label: "Application Tracker", page: "tracker", icon: ClipboardList },
  { label: "Application History", page: "history", icon: History },
  { label: "API & Cost Usage", page: "usage", icon: DollarSign },
  { label: "Settings", page: "settings", icon: Settings },
  { label: "Security", page: "security", icon: Shield },
];

export function AppShell({
  activePage,
  onNavigate,
  children,
}: {
  activePage: ActivePage;
  onNavigate: (page: ActivePage) => void;
  children: ReactNode;
}) {
  const { user, logout } = useAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  function handleMobileNav(page: ActivePage) {
    onNavigate(page);
    setMobileMenuOpen(false);
  }

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col md:flex-row">
      {/* Desktop Sidebar */}
      <aside className="hidden md:flex md:w-64 md:flex-col bg-slate-900 text-slate-100 shrink-0">
        <div className="px-5 py-5 border-b border-slate-800 flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-brand-600 flex items-center justify-center">
            <Activity className="h-5 w-5 text-white" />
          </div>
          <div>
            <p className="font-semibold text-base tracking-tight">JobPilot AI</p>
            <p className="text-xs text-slate-400">Personal Auto-Apply</p>
          </div>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = item.page === activePage;

            return (
              <button
                key={item.label}
                type="button"
                onClick={() => onNavigate(item.page)}
                className={`w-full flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium text-left transition ${
                  isActive
                    ? "bg-brand-600 text-white"
                    : "text-slate-200 hover:bg-slate-800"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4 shrink-0" />
                  {item.label}
                </span>
              </button>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-800">
          <p className="text-xs text-slate-400 truncate mb-2">{user?.email}</p>
          <button
            type="button"
            onClick={logout}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-sm transition"
          >
            <LogOut className="h-4 w-4" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Mobile Header */}
      <header className="md:hidden bg-slate-900 text-white px-4 py-3 flex items-center justify-between sticky top-0 z-30">
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            aria-label="Open navigation menu"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            className="p-1.5 rounded-md bg-slate-800 text-slate-200"
          >
            {mobileMenuOpen ? (
              <X className="h-4 w-4" />
            ) : (
              <Menu className="h-4 w-4" />
            )}
          </button>
          <div className="h-8 w-8 rounded-lg bg-brand-600 flex items-center justify-center">
            <Activity className="h-4 w-4 text-white" />
          </div>
          <span className="font-semibold text-sm">JobPilot AI</span>
        </div>
        <button
          type="button"
          onClick={logout}
          className="inline-flex items-center gap-1.5 text-xs bg-slate-800 px-2.5 py-1.5 rounded-md"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign Out
        </button>
      </header>

      {/* Mobile Full Navigation Drawer */}
      {mobileMenuOpen && (
        <div className="md:hidden fixed inset-0 top-14 z-20 bg-slate-900/95 text-slate-100 p-4 overflow-y-auto">
          <nav className="space-y-1.5">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = item.page === activePage;
              return (
                <button
                  key={item.label}
                  type="button"
                  onClick={() => handleMobileNav(item.page)}
                  className={`w-full flex items-center gap-3 px-3.5 py-3 rounded-lg text-sm font-medium text-left ${
                    isActive
                      ? "bg-brand-600 text-white"
                      : "text-slate-200 hover:bg-slate-800"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  {item.label}
                </button>
              );
            })}
          </nav>
        </div>
      )}

      {/* Main Content */}
      <main className="flex-1 p-4 sm:p-6 lg:p-8 pb-20 md:pb-8 max-w-7xl w-full mx-auto">
        {children}
      </main>

      {/* Mobile Bottom Navigation */}
      <nav
        aria-label="Mobile navigation"
        className="md:hidden fixed bottom-0 inset-x-0 bg-white border-t border-slate-200 px-2 py-1.5 flex justify-around z-20"
      >
        <button
          type="button"
          onClick={() => onNavigate("dashboard")}
          className={`flex flex-col items-center text-[11px] font-medium px-2 py-1 ${
            activePage === "dashboard" ? "text-brand-600" : "text-slate-600"
          }`}
        >
          <LayoutDashboard className="h-4 w-4 mb-0.5" />
          Dashboard
        </button>
        <button
          type="button"
          onClick={() => onNavigate("search")}
          className={`flex flex-col items-center text-[11px] font-medium px-2 py-1 ${
            activePage === "search" ? "text-brand-600" : "text-slate-600"
          }`}
        >
          <Search className="h-4 w-4 mb-0.5" />
          Search
        </button>
        <button
          type="button"
          onClick={() => onNavigate("results")}
          className={`flex flex-col items-center text-[11px] font-medium px-2 py-1 ${
            activePage === "results" ? "text-brand-600" : "text-slate-600"
          }`}
        >
          <Briefcase className="h-4 w-4 mb-0.5" />
          Jobs
        </button>
        <button
          type="button"
          onClick={() => onNavigate("vault")}
          className={`flex flex-col items-center text-[11px] font-medium px-2 py-1 ${
            activePage === "vault" ? "text-brand-600" : "text-slate-600"
          }`}
        >
          <FileText className="h-4 w-4 mb-0.5" />
          Vault
        </button>
        <button
          type="button"
          onClick={() => onNavigate("tracker")}
          className={`flex flex-col items-center text-[11px] font-medium px-2 py-1 ${
            activePage === "tracker" ? "text-brand-600" : "text-slate-600"
          }`}
        >
          <ClipboardList className="h-4 w-4 mb-0.5" />
          Tracker
        </button>
      </nav>
    </div>
  );
}
