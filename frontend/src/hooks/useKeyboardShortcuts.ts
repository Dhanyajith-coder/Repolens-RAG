import { useEffect, useRef, useState } from 'react';
import { NavigationSection } from '../types/repolens';

export const SECTION_CHORD_MAP: Record<string, { section: NavigationSection; label: string }> = {
  o: { section: 'overview', label: 'Home' },
  r: { section: 'analysis', label: 'Repository Analysis' },
  a: { section: 'architecture', label: 'Architecture' },
  c: { section: 'assistant', label: 'AI Assistant' },
  h: { section: 'history', label: 'Analysis History' },
  s: { section: 'settings', label: 'Settings' },
};

export const NUMBER_TAB_MAP: Record<string, NavigationSection> = {
  '1': 'overview',
  '2': 'analysis',
  '3': 'architecture',
  '4': 'assistant',
};

interface UseKeyboardShortcutsOptions {
  isPaletteOpen: boolean;
  hasActiveModal?: boolean;
  onTogglePalette: () => void;
  onClosePalette: () => void;
  onEscape?: () => void;
  onNavigate: (section: NavigationSection) => void;
}

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tagName = target.tagName.toLowerCase();
  if (tagName === 'input' || tagName === 'textarea' || tagName === 'select') {
    return true;
  }
  return target.isContentEditable;
}

export function useKeyboardShortcuts({
  isPaletteOpen,
  hasActiveModal = false,
  onTogglePalette,
  onClosePalette,
  onEscape,
  onNavigate,
}: UseKeyboardShortcutsOptions) {
  const [pendingPrefix, setPendingPrefix] = useState<'g' | null>(null);
  const chordTimerRef = useRef<number | null>(null);

  useEffect(() => {
    const clearPendingChord = () => {
      if (chordTimerRef.current !== null) {
        window.clearTimeout(chordTimerRef.current);
        chordTimerRef.current = null;
      }
      setPendingPrefix(null);
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      const key = event.key.toLowerCase();

      // Ctrl+K or Cmd+K toggles the Command Palette even from inputs
      if ((event.ctrlKey || event.metaKey) && !event.altKey && key === 'k') {
        event.preventDefault();
        clearPendingChord();
        onTogglePalette();
        return;
      }

      // Escape closes palette, cancels pending chord, or closes active modal/inspector
      if (event.key === 'Escape') {
        if (isPaletteOpen) {
          event.preventDefault();
          onClosePalette();
          return;
        }
        if (pendingPrefix) {
          clearPendingChord();
          return;
        }
        if (onEscape) {
          onEscape();
        }
        return;
      }

      // Do not trigger global shortcuts when palette/modal is open or typing in form fields
      if (isPaletteOpen || hasActiveModal || isEditableTarget(event.target)) {
        return;
      }

      // Ignore modified keystrokes for navigation shortcuts
      if (event.ctrlKey || event.metaKey || event.altKey) {
        return;
      }

      // Direct 1 / 2 / 3 / 4 tab switching
      const directTab = NUMBER_TAB_MAP[event.key];
      if (directTab) {
        event.preventDefault();
        clearPendingChord();
        onNavigate(directTab);
        return;
      }

      if (pendingPrefix === 'g') {
        const match = SECTION_CHORD_MAP[key];
        clearPendingChord();
        if (match) {
          event.preventDefault();
          onNavigate(match.section);
        }
        return;
      }

      if (key === 'g') {
        event.preventDefault();
        setPendingPrefix('g');
        if (chordTimerRef.current !== null) {
          window.clearTimeout(chordTimerRef.current);
        }
        chordTimerRef.current = window.setTimeout(() => {
          setPendingPrefix(null);
          chordTimerRef.current = null;
        }, 1400);
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      if (chordTimerRef.current !== null) {
        window.clearTimeout(chordTimerRef.current);
        chordTimerRef.current = null;
      }
    };
  }, [
    isPaletteOpen,
    hasActiveModal,
    pendingPrefix,
    onTogglePalette,
    onClosePalette,
    onEscape,
    onNavigate,
  ]);

  return { pendingPrefix };
}
