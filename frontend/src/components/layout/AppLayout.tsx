import React, { useEffect, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  CheckSquare,
  Clock,
  FileText,
  LayoutDashboard,
  Menu,
  MessageSquare,
  Search,
  Settings,
  X,
} from 'lucide-react';
import { fetchSystemStatus } from '../../services/api';
import type { SystemStatus } from '../../types';

const navItems = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/documents', label: 'Documents', icon: FileText },
  { to: '/ask', label: 'Ask GARDM', icon: MessageSquare },
  { to: '/search', label: 'Search', icon: Search },
  { to: '/verification', label: 'Verification', icon: CheckSquare },
  { to: '/history', label: 'Pipeline History', icon: Clock },
  { to: '/evaluation', label: 'Evaluation', icon: BarChart3 },
  { to: '/settings', label: 'Settings', icon: Settings },
  { to: '/status', label: 'System Status', icon: Activity },
];

function StatusDot({ ok }: { ok: boolean }) {
  return (
    <span
      className={`inline-block h-2 w-2 rounded-full ${
        ok ? 'bg-neutral-900' : 'bg-neutral-400 ring-2 ring-neutral-300'
      }`}
    />
  );
}

export function AppLayout() {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [backendError, setBackendError] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const loadStatus = async () => {
    try {
      const data = await fetchSystemStatus();
      setStatus(data);
      setBackendError(false);
    } catch {
      setBackendError(true);
    }
  };

  useEffect(() => {
    loadStatus();
    const timer = setInterval(loadStatus, 15000);
    return () => clearInterval(timer);
  }, []);

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-white border-r border-neutral-200">
      <div>
        <div className="flex items-center justify-between px-5 py-5 border-b border-neutral-200">
          <div>
            <span className="text-lg font-semibold tracking-tight text-neutral-950">
              GARDM
            </span>
            <p className="text-xs text-neutral-500 mt-0.5">
              Local Document Intelligence
            </p>
          </div>
          <button
            type="button"
            className="lg:hidden p-1 text-neutral-600 hover:text-neutral-900"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="p-3 space-y-1">
          {navItems.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 text-sm rounded-md transition-colors ${
                  isActive
                    ? 'bg-neutral-900 text-white font-medium'
                    : 'text-neutral-700 hover:bg-neutral-100 hover:text-neutral-950'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
      </div>

      <div className="p-4 border-t border-neutral-200 bg-neutral-50 space-y-2 text-xs">
        <p className="font-medium text-neutral-700 uppercase tracking-wider text-[11px]">
          Local System Status
        </p>
        <div className="flex items-center justify-between text-neutral-600">
          <span>Backend API</span>
          <span className="flex items-center gap-1.5 font-medium text-neutral-800">
            <StatusDot ok={!backendError && Boolean(status?.backend.available)} />
            {!backendError && status?.backend.available ? 'Online' : 'Offline'}
          </span>
        </div>
        <div className="flex items-center justify-between text-neutral-600">
          <span>Ollama</span>
          <span className="flex items-center gap-1.5 font-medium text-neutral-800">
            <StatusDot ok={Boolean(status?.ollama.available)} />
            {status?.ollama.available ? 'Running' : 'Stopped'}
          </span>
        </div>
        <div className="flex items-center justify-between text-neutral-600">
          <span>Local AI (Qwen3 4B)</span>
          <span className="flex items-center gap-1.5 font-medium text-neutral-800">
            <StatusDot ok={Boolean(status?.llm_model.available)} />
            {status?.llm_model.available ? 'Ready' : 'Unavailable'}
          </span>
        </div>
        <div className="flex items-center justify-between text-neutral-600">
          <span>BGE Embeddings</span>
          <span className="flex items-center gap-1.5 font-medium text-neutral-800">
            <StatusDot ok={Boolean(status?.embedding_model.available)} />
            {status?.embedding_model.available ? 'Ready' : 'On Demand'}
          </span>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-neutral-50 text-neutral-900">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 sticky top-0 h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Sidebar */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64 h-full">{sidebarContent}</div>
          <div
            className="flex-1 bg-black/30"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="lg:hidden flex items-center justify-between px-4 py-3 bg-white border-b border-neutral-200">
          <span className="font-semibold text-neutral-950">GARDM</span>
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            className="p-1.5 rounded border border-neutral-200 text-neutral-700"
            aria-label="Open navigation"
          >
            <Menu className="h-5 w-5" />
          </button>
        </header>

        <main className="flex-1 p-6 lg:p-8 max-w-7xl w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
