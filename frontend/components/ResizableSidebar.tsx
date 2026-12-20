"use client";

import { ReactNode, useCallback, useEffect, useRef, useState } from "react";

const DEFAULT_SIDEBAR_WIDTH = 270;
const MIN_SIDEBAR_WIDTH = 240;
const MAX_SIDEBAR_WIDTH = 380;
const STORAGE_KEY = "edugenius_sidebar_width_v2";

interface ResizableSidebarProps {
  children: ReactNode;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  collapsed?: boolean;
  defaultWidth?: number;
  minWidth?: number;
  maxWidth?: number;
  storageKey?: string;
}

export default function ResizableSidebar({
  children,
  mobileOpen,
  onCloseMobile,
  collapsed = false,
  defaultWidth = DEFAULT_SIDEBAR_WIDTH,
  minWidth = MIN_SIDEBAR_WIDTH,
  maxWidth = MAX_SIDEBAR_WIDTH,
  storageKey = STORAGE_KEY,
}: ResizableSidebarProps) {
  const [width, setWidth] = useState<number>(defaultWidth);
  const [isDragging, setIsDragging] = useState(false);
  const asideRef = useRef<HTMLElement>(null);
  const widthRef = useRef(width);

  useEffect(() => {
    widthRef.current = width;
  }, [width]);

  const clampWidth = useCallback(
    (value: number) => Math.min(maxWidth, Math.max(minWidth, value)),
    [minWidth, maxWidth]
  );

  // Restore persisted width from localStorage after mount
  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (!active) return;
      try {
        const saved = localStorage.getItem(storageKey);
        if (saved) {
          const parsed = Number(saved);
          if (!Number.isNaN(parsed)) {
            const clamped = clampWidth(parsed);
            setWidth(clamped);
            widthRef.current = clamped;
          }
        }
      } catch {
        // Ignore storage access errors
      }
    });
    return () => {
      active = false;
    };
  }, [clampWidth, storageKey]);

  const persistWidth = useCallback(
    (nextWidth: number) => {
      try {
        localStorage.setItem(storageKey, String(Math.round(nextWidth)));
      } catch {
        // Ignore storage quota errors
      }
    },
    [storageKey]
  );

  // Handle mouse drag resizing on desktop
  useEffect(() => {
    if (!isDragging) return;

    const handleMouseMove = (event: MouseEvent) => {
      const leftOffset = asideRef.current?.getBoundingClientRect().left ?? 0;
      const nextWidth = clampWidth(event.clientX - leftOffset);
      setWidth(nextWidth);
      widthRef.current = nextWidth;
    };

    const handleMouseUp = () => {
      setIsDragging(false);
      persistWidth(widthRef.current);
    };

    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";

    window.addEventListener("mousemove", handleMouseMove);
    window.addEventListener("mouseup", handleMouseUp);

    return () => {
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
      window.removeEventListener("mousemove", handleMouseMove);
      window.removeEventListener("mouseup", handleMouseUp);
    };
  }, [isDragging, clampWidth, persistWidth]);

  // Close mobile drawer on Escape key
  useEffect(() => {
    if (!mobileOpen) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onCloseMobile();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mobileOpen, onCloseMobile]);

  const handleDividerKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      const next = clampWidth(width - 16);
      setWidth(next);
      persistWidth(next);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      const next = clampWidth(width + 16);
      setWidth(next);
      persistWidth(next);
    }
  };

  return (
    <>
      {/* Desktop Resizable Sidebar */}
      {!collapsed && (
        <aside
          ref={asideRef}
          style={{ width: `${width}px` }}
          className="relative hidden shrink-0 border-r border-line bg-card transition-[width] duration-150 lg:flex lg:h-full lg:flex-col"
        >
          <div className="flex h-full w-full flex-col overflow-hidden">
            {children}
          </div>

          {/* Draggable Vertical Divider */}
          <div
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize sidebar"
            aria-valuemin={minWidth}
            aria-valuemax={maxWidth}
            aria-valuenow={Math.round(width)}
            tabIndex={0}
            onMouseDown={(e) => {
              e.preventDefault();
              setIsDragging(true);
            }}
            onDoubleClick={() => {
              const reset = clampWidth(defaultWidth);
              setWidth(reset);
              persistWidth(reset);
            }}
            onKeyDown={handleDividerKeyDown}
            title="Drag to resize sidebar (double-click to reset)"
            className={`group absolute -right-1 top-0 z-20 flex h-full w-2 cursor-col-resize items-center justify-center focus:outline-none ${
              isDragging ? "bg-accent/15" : ""
            }`}
          >
            <span
              className={`h-full w-0.5 transition-colors duration-150 ${
                isDragging
                  ? "bg-accent"
                  : "bg-transparent group-hover:bg-accent/60 group-focus-visible:bg-accent"
              }`}
            />
          </div>
        </aside>
      )}

      {/* Mobile & Tablet Slide-in Navigation Drawer */}
      <div
        className={`fixed inset-0 z-50 lg:hidden ${
          mobileOpen ? "pointer-events-auto" : "pointer-events-none"
        }`}
        aria-hidden={!mobileOpen}
      >
        <div
          onClick={onCloseMobile}
          className={`fixed inset-0 bg-black/40 backdrop-blur-xs transition-opacity duration-200 ${
            mobileOpen ? "opacity-100" : "opacity-0"
          }`}
        />
        <div
          className={`relative z-10 flex h-full w-[min(85vw,320px)] max-w-full flex-col border-r border-line bg-card shadow-2xl transition-transform duration-200 ease-out touch-pan-y ${
            mobileOpen ? "translate-x-0" : "-translate-x-full"
          }`}
        >
          {children}
        </div>
      </div>
    </>
  );
}
