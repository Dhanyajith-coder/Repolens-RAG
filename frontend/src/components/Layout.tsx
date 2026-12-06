import React, { useState } from 'react';
import {
  Activity,
  Bell,
  GitBranch,
  History,
  LayoutDashboard,
  Menu,
  MessageSquareCode,
  Network,
  Search,
  Settings,
  User,
  X,
} from 'lucide-react';
import { NavigationSection, RepositoryInfo } from '../types/repolens';
import { BrandLogo } from './BrandLogo';

interface LayoutProps {
  activeSection: NavigationSection;
  onSelectSection: (section: NavigationSection) => void;
  activeRepo: RepositoryInfo;
  backendConnected: boolean;
  mobileMenuOpen: boolean;
  onOpenMobileMenu: () => void;
  onCloseMobileMenu: () => void;
  onOpenCommandPalette: () => void;
  children: React.ReactNode;
}

const RAIL_ITEMS: {
  id: NavigationSection;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}[] = [
  { id: 'overview', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'analysis', label: 'Analytics', icon: Activity },
  { id: 'architecture', label: 'Architecture', icon: Network },
  { id: 'assistant', label: 'AI Assistant', icon: MessageSquareCode },
  { id: 'history', label: 'History', icon: History },
  { id: 'settings', label: 'Settings', icon: Settings },
];

const HEADER_PILL_TABS: { id: NavigationSection; label: string }[] = [
  { id: 'overview', label: 'Dashboard' },
  { id: 'analysis', label: 'Analytics' },
  { id: 'architecture', label: 'Architecture' },
  { id: 'assistant', label: 'AI Assistant' },
  { id: 'history', label: 'History' },
];

export const Layout: React.FC<LayoutProps> = ({
  activeSection,
  onSelectSection,
  activeRepo,
  backendConnected,
  mobileMenuOpen,
  onOpenMobileMenu,
  onCloseMobileMenu,
  onOpenCommandPalette,
  children,
}) => {
  const [notificationsOpen, setNotificationsOpen] = useState(false);

  const handleNavSelect = (section: NavigationSection) => {
    onSelectSection(section);
    onCloseMobileMenu();
    setNotificationsOpen(false);
  };

  return (
    <div className="min-h-screen w-full bg-[#f4f5f7] text-[#18181b] p-3 sm:p-5 lg:p-6">
      <div className="max-w-[1600px] mx-auto flex gap-5 items-start">
        {/* 1. Left Icon Navigation Rail (Dark Capsule Vertical Sidebar) */}
        <aside
          aria-label="Icon navigation rail"
          className="hidden lg:flex flex-col items-center justify-between w-[72px] shrink-0 py-4 px-2 rounded-full bg-[#18181b] text-white shadow-[0_14px_34px_rgba(24,24,27,0.16)] sticky top-6 h-[calc(100vh-3rem)] z-30"
        >
          {/* Top Brand Mark */}
          <button
            type="button"
            onClick={() => handleNavSelect('overview')}
            title="RepoLens Dashboard"
            aria-label="RepoLens Dashboard"
            className="w-11 h-11 rounded-full bg-white/10 hover:bg-white/15 flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#c4b5fd]"
          >
            <BrandLogo className="w-7 h-7" />
          </button>

          {/* Center Rounded Section Icons */}
          <div className="flex flex-col items-center gap-2">
            {RAIL_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = activeSection === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleNavSelect(item.id)}
                  title={item.label}
                  aria-label={item.label}
                  aria-current={isActive ? 'page' : undefined}
                  className={`w-11 h-11 rounded-full flex items-center justify-center transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#c4b5fd] ${
                    isActive
                      ? 'bg-white text-[#18181b] shadow-[0_4px_14px_rgba(255,255,255,0.22)]'
                      : 'text-zinc-400 hover:text-white hover:bg-white/10'
                  }`}
                >
                  <Icon className="w-[18px] h-[18px]" />
                </button>
              );
            })}
          </div>

          {/* Bottom Workspace Status Trigger */}
          <button
            type="button"
            onClick={() => handleNavSelect('settings')}
            title={backendConnected ? 'FastAPI Connected' : 'Demo Preview Mode · Settings'}
            aria-label="Backend connection status"
            className="w-10 h-10 rounded-full bg-white/10 hover:bg-white/15 flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#c4b5fd]"
          >
            <span
              className={`w-2.5 h-2.5 rounded-full ${
                backendConnected
                  ? 'bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.8)]'
                  : 'bg-[#c4b5fd] shadow-[0_0_8px_rgba(196,181,253,0.8)]'
              }`}
            />
          </button>
        </aside>

        {/* Mobile Drawer Backdrop */}
        {mobileMenuOpen && (
          <div
            className="fixed inset-0 z-40 bg-black/40 backdrop-blur-sm lg:hidden"
            onClick={onCloseMobileMenu}
            aria-hidden="true"
          />
        )}

        {/* Mobile Slide-In Dark Navigation Drawer */}
        <aside
          aria-label="Mobile navigation"
          className={`fixed inset-y-3 left-3 w-[272px] z-50 rounded-[28px] bg-[#18181b] text-white p-5 flex flex-col justify-between shadow-2xl lg:hidden transition-transform duration-200 ease-out ${
            mobileMenuOpen ? 'translate-x-0' : '-translate-x-[115%]'
          }`}
        >
          <div className="space-y-6">
            <div className="flex items-center justify-between pb-4 border-b border-white/10">
              <div className="flex items-center gap-3">
                <BrandLogo className="w-8 h-8" />
                <span className="font-display text-lg font-semibold text-white">
                  RepoLens
                </span>
              </div>
              <button
                type="button"
                onClick={onCloseMobileMenu}
                aria-label="Close navigation menu"
                className="w-9 h-9 rounded-full bg-white/10 hover:bg-white/15 flex items-center justify-center text-zinc-300"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-1.5">
              {RAIL_ITEMS.map((item) => {
                const Icon = item.icon;
                const isActive = activeSection === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => handleNavSelect(item.id)}
                    className={`w-full flex items-center gap-3 px-4 py-2.5 rounded-full text-xs font-medium transition-colors whitespace-nowrap ${
                      isActive
                        ? 'bg-white text-[#18181b] font-semibold'
                        : 'text-zinc-400 hover:text-white hover:bg-white/10'
                    }`}
                  >
                    <Icon className="w-4 h-4 shrink-0" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="pt-4 border-t border-white/10 text-xs text-zinc-400 space-y-1">
            <div className="font-mono text-white truncate">
              {activeRepo.owner}/{activeRepo.name}
            </div>
            <div className="flex items-center gap-1.5 font-mono text-[11px]">
              <GitBranch className="w-3 h-3" />
              <span>{activeRepo.selectedRef.value}</span>
              <span>·</span>
              <span>DEMO</span>
            </div>
          </div>
        </aside>

        {/* Right Column: Top Header Navigation Bar + Main Viewport Area */}
        <div className="flex-1 min-w-0 flex flex-col gap-5">
          {/* 2. Top Header Navigation Bar */}
          <header className="flex flex-wrap items-center justify-between gap-4 pt-0.5">
            {/* Left Side: App Title ("RepoLens") + Navigation Tabs Inside Dark Pill Container */}
            <div className="flex flex-wrap items-center gap-4 min-w-0">
              <button
                type="button"
                onClick={onOpenMobileMenu}
                aria-label="Open navigation menu"
                className="lg:hidden w-10 h-10 rounded-full bg-[#18181b] text-white flex items-center justify-center shrink-0 shadow-sm"
              >
                <Menu className="w-4 h-4" />
              </button>

              <button
                type="button"
                onClick={() => handleNavSelect('overview')}
                className="font-display text-xl sm:text-2xl font-bold tracking-tight text-[#18181b] whitespace-nowrap shrink-0 focus-visible:outline-none"
              >
                RepoLens
              </button>

              {/* Dark Pill Container with Capsule Tabs */}
              <div
                role="navigation"
                aria-label="Main navigation tabs"
                className="hidden md:flex items-center gap-1 p-1.5 rounded-full bg-[#18181b] shadow-[0_6px_20px_rgba(24,24,27,0.12)]"
              >
                {HEADER_PILL_TABS.map((tab) => {
                  const isActive = activeSection === tab.id;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => handleNavSelect(tab.id)}
                      className={`px-4 py-1.5 rounded-full text-xs font-medium transition-all duration-150 whitespace-nowrap shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#c4b5fd] ${
                        isActive
                          ? 'bg-white text-[#18181b] font-semibold shadow-sm'
                          : 'text-zinc-300 hover:text-white hover:bg-white/10'
                      }`}
                    >
                      {tab.label}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Right Side: Soft Light Search Bar, Red Notification Pill Badge, Round User Avatar */}
            <div className="flex items-center gap-2.5 ml-auto shrink-0 relative">
              {/* Soft Light Search Bar */}
              <button
                type="button"
                onClick={onOpenCommandPalette}
                aria-label="Open Search Command Palette (Ctrl+K)"
                className="h-10 sm:h-11 px-3.5 sm:px-4 rounded-full bg-white border border-[#e4e4e7] hover:border-[#d4d4d8] shadow-[0_4px_20px_rgba(0,0,0,0.04)] text-xs text-[#71717a] hover:text-[#18181b] inline-flex items-center gap-2.5 transition-all whitespace-nowrap shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#18181b]/20"
              >
                <Search className="w-3.5 h-3.5 text-[#71717a]" />
                <span className="hidden sm:inline">Search</span>
                <kbd className="px-2 py-0.5 rounded-full bg-[#f4f5f7] border border-[#e4e4e7] font-mono text-[10px] text-[#71717a]">
                  Ctrl+K
                </kbd>
              </button>

              {/* Red Notification Pill Badge */}
              <button
                type="button"
                onClick={() => setNotificationsOpen((prev) => !prev)}
                aria-label="View repository alerts"
                aria-expanded={notificationsOpen}
                className="h-10 sm:h-11 px-3 rounded-full bg-white border border-[#e4e4e7] hover:border-[#d4d4d8] shadow-[0_4px_20px_rgba(0,0,0,0.04)] inline-flex items-center gap-2 transition-all shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#18181b]/20"
              >
                <Bell className="w-4 h-4 text-[#18181b]" />
                <span className="px-2 py-0.5 rounded-full bg-[#ef4444] text-white font-mono text-[11px] font-semibold leading-none tabular-nums">
                  1
                </span>
              </button>

              {/* Round User Profile Avatar Button */}
              <button
                type="button"
                onClick={() => handleNavSelect('settings')}
                aria-label="Workspace settings and profile"
                title="Workspace Settings"
                className="w-10 h-10 sm:w-11 sm:h-11 rounded-full p-0.5 bg-gradient-to-br from-[#c4b5fd] via-[#fda4af] to-[#93c5fd] shadow-[0_4px_20px_rgba(0,0,0,0.08)] hover:scale-[1.03] transition-transform shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#18181b]/30"
              >
                <span className="w-full h-full rounded-full bg-[#18181b] text-white flex items-center justify-center">
                  <User className="w-4 h-4" />
                </span>
              </button>

              {/* Notification Popover */}
              {notificationsOpen && (
                <div className="absolute right-0 top-13 w-80 rounded-[24px] bg-white border border-[#e4e4e7] shadow-[0_14px_40px_rgba(0,0,0,0.1)] p-4 z-40 space-y-3">
                  <div className="flex items-center justify-between text-xs pb-2 border-b border-[#e4e4e7]">
                    <span className="font-semibold text-[#18181b]">Workspace Alerts</span>
                    <span className="font-mono text-[10px] text-[#71717a]">DEMO</span>
                  </div>
                  <div className="text-xs space-y-1">
                    <div className="font-medium text-[#18181b]">
                      Circular import flagged
                    </div>
                    <p className="text-[#71717a] leading-relaxed">
                      <span className="font-mono text-[#18181b]">dep_builder.py</span> ↔{' '}
                      <span className="font-mono text-[#18181b]">hybrid_rag.py</span> cycle
                      detected in NetworkX graph preview.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleNavSelect('architecture')}
                    className="w-full py-2 px-4 rounded-full bg-[#18181b] text-white text-xs font-medium hover:bg-[#27272a] transition-colors"
                  >
                    Inspect in Architecture Explorer
                  </button>
                </div>
              )}
            </div>
          </header>

          {/* 3. Main Viewport Area (Spacious #f4f5f7 Container for Multi-Grid Dashboard Cards) */}
          <main className="flex-1 min-w-0 w-full">
            {children}
          </main>
        </div>
      </div>
    </div>
  );
};
