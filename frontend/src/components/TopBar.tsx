import React from 'react';
import { Menu } from 'lucide-react';
import { NavigationSection } from '../types/repolens';

interface TopBarProps {
  activeSection: NavigationSection;
  onOpenMobileMenu: () => void;
  onNavigate: (section: NavigationSection) => void;
}

const NAV_TABS: { id: NavigationSection; label: string }[] = [
  { id: 'overview', label: 'Overview' },
  { id: 'analysis', label: 'Repository Analysis' },
  { id: 'architecture', label: 'Architecture' },
  { id: 'assistant', label: 'AI Assistant' },
  { id: 'history', label: 'History' },
  { id: 'settings', label: 'Settings' },
];

export const TopBar: React.FC<TopBarProps> = ({
  activeSection,
  onOpenMobileMenu,
  onNavigate,
}) => {
  return (
    <header className="flex items-center justify-between gap-4 border-b border-[#C94A3E]/30 pb-3 shrink-0">
      <div className="flex items-center gap-3 lg:hidden">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="w-10 h-10 border border-[#C94A3E]/45 bg-[#0B0F16]/80 flex items-center justify-center text-[#D6DCE5] shrink-0"
        >
          <Menu className="w-4 h-4 text-[#C94A3E]" />
        </button>
        <span className="font-sans font-extralight uppercase tracking-[0.28em] text-sm text-[#E8ECF2]">
          RepoLens
        </span>
      </div>

      <nav
        aria-label="Primary navigation"
        className="flex items-center gap-6 overflow-x-auto max-w-full no-scrollbar"
      >
        {NAV_TABS.map((tab) => {
          const isActive = activeSection === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onNavigate(tab.id)}
              className={`spatial-nav-tab py-2 border-b text-[11px] uppercase tracking-[0.22em] whitespace-nowrap shrink-0 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#C94A3E] ${
                isActive
                  ? 'border-[#C94A3E] text-[#E8ECF2] font-light'
                  : 'border-transparent text-[#7F8997] hover:text-[#D6DCE5] font-extralight'
              }`}
            >
              {tab.label}
            </button>
          );
        })}
      </nav>
    </header>
  );
};
