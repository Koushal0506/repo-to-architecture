import { useRef, useState, type ReactNode } from "react";
import { GripVertical, Layers, MessageSquareCode } from "lucide-react";

interface WorkspaceLayoutProps {
  leftPanel: ReactNode;
  rightPanel: ReactNode;
}

type MobileTab = "chat" | "canvas";

const MIN_LEFT_PERCENT = 28;
const MAX_LEFT_PERCENT = 72;

/**
 * Responsive workspace:
 * - >= 1024px (lg): split-screen with a draggable horizontal divider.
 * - < 1024px: stacked view switched via Chat / Canvas tabs.
 */
export function WorkspaceLayout({ leftPanel, rightPanel }: WorkspaceLayoutProps) {
  const [leftPercent, setLeftPercent] = useState(42);
  const [activeTab, setActiveTab] = useState<MobileTab>("chat");
  const containerRef = useRef<HTMLDivElement | null>(null);

  function handlePointerDown(event: React.PointerEvent<HTMLDivElement>) {
    event.preventDefault();
    const container = containerRef.current;
    if (!container) {
      return;
    }

    function onPointerMove(moveEvent: PointerEvent) {
      if (!container) {
        return;
      }
      const rect = container.getBoundingClientRect();
      if (rect.width <= 0) {
        return;
      }
      const rawPercent = ((moveEvent.clientX - rect.left) / rect.width) * 100;
      const clamped = Math.min(
        MAX_LEFT_PERCENT,
        Math.max(MIN_LEFT_PERCENT, rawPercent),
      );
      setLeftPercent(clamped);
    }

    function onPointerUp() {
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
    }

    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp);
  }

  return (
    <div className="flex flex-1 flex-col overflow-hidden bg-slate-50">
      {/* Mobile / tablet tab bar (< 1024px) */}
      <div
        role="tablist"
        aria-label="Workspace panels"
        className="flex border-b border-slate-200 bg-white px-4 lg:hidden"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "chat"}
          onClick={() => setActiveTab("chat")}
          className={`flex flex-1 items-center justify-center gap-2 border-b-2 py-2.5 text-sm font-medium transition-colors ${
            activeTab === "chat"
              ? "border-slate-900 text-slate-900"
              : "border-transparent text-slate-500 hover:text-slate-700"
          }`}
        >
          <MessageSquareCode className="h-4 w-4" aria-hidden="true" />
          Chat
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "canvas"}
          onClick={() => setActiveTab("canvas")}
          className={`flex flex-1 items-center justify-center gap-2 border-b-2 py-2.5 text-sm font-medium transition-colors ${
            activeTab === "canvas"
              ? "border-slate-900 text-slate-900"
              : "border-transparent text-slate-500 hover:text-slate-700"
          }`}
        >
          <Layers className="h-4 w-4" aria-hidden="true" />
          Canvas
        </button>
      </div>

      {/* Desktop split-screen (>= 1024px) & stacked mobile (< 1024px) */}
      <div
        ref={containerRef}
        className="flex flex-1 flex-col overflow-hidden lg:flex-row"
      >
        <section
          aria-label="Repository Chat"
          style={{ flexBasis: `${leftPercent}%` }}
          className={`min-w-0 flex-1 flex-col overflow-y-auto bg-white lg:flex lg:flex-none lg:border-r lg:border-slate-200 ${
            activeTab === "chat" ? "flex" : "hidden"
          }`}
        >
          {leftPanel}
        </section>

        {/* Draggable divider on desktop */}
        <div
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize chat and canvas panels"
          onPointerDown={handlePointerDown}
          className="hidden w-1.5 shrink-0 cursor-col-resize items-center justify-center bg-slate-100 hover:bg-slate-200 active:bg-slate-300 lg:flex"
        >
          <GripVertical className="h-4 w-4 text-slate-400" aria-hidden="true" />
        </div>

        <section
          aria-label="Architecture Canvas"
          className={`min-w-0 flex-1 flex-col overflow-y-auto bg-slate-50 lg:flex ${
            activeTab === "canvas" ? "flex" : "hidden"
          }`}
        >
          {rightPanel}
        </section>
      </div>
    </div>
  );
}
