"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Bell, Moon, Sun, Search, LogOut, User, Settings, ChevronDown } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { useTheme } from "@/contexts/ThemeContext";
import { api } from "@/lib/api";
import { useEventStore } from "@/lib/stores/useEventStore";

export function Header() {
  const { user, logout } = useAuth();
  const { isDark, toggle } = useTheme();
  const [unreadCount, setUnreadCount] = useState(0);
  const [showUserMenu, setShowUserMenu] = useState(false);
  const [showNotifications, setShowNotifications] = useState(false);
  const [notifications, setNotifications] = useState<{ id: string; title: string; message: string; read: boolean; link?: string }[]>([]);

  useEffect(() => {
    if (!user) return;
    const fetchUnread = () =>
      api.getUnreadCount()
        .then(r => setUnreadCount(r.count))
        .catch(() => {});
    fetchUnread();
    
    // Listen for real-time notifications
    const unsub = useEventStore.getState().subscribe("notification.created", (e) => {
      setUnreadCount((prev) => prev + 1);
      
      // If notifications dropdown is open, prepend it
      if (showNotifications) {
        setNotifications((prev) => [
          {
            id: e.event_id,
            title: e.payload.title || "New Notification",
            message: e.payload.message || "",
            read: false
          },
          ...prev
        ]);
      }
    });

    return () => {
      unsub();
    };
  }, [user, showNotifications]);

  const openNotifications = async () => {
    setShowNotifications(v => !v);
    if (!showNotifications) {
      const data = await api.listNotifications({ unread_only: false, limit: 10 }).catch(() => ({ notifications: [] }));
      setNotifications(data.notifications || []);
      setUnreadCount(0);
      api.markAllRead().catch(() => {});
    }
  };

  const initials = user?.name
    ? user.name.split(" ").map(n => n[0]).join("").toUpperCase().slice(0, 2)
    : "?";

  return (
    <header
      className="h-14 flex items-center gap-4 px-6 border-b shrink-0"
      style={{ background: "var(--surface)", borderColor: "var(--border)" }}
    >
      {/* Search */}
      <div className="flex-1 max-w-sm relative">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[var(--text-muted)]" />
        <input
          placeholder="Search projects, models..."
          className="w-full pl-9 pr-4 py-1.5 text-sm rounded-lg bg-transparent border"
          style={{ borderColor: "var(--border)", color: "var(--text-secondary)" }}
        />
      </div>

      <div className="flex items-center gap-2 ml-auto">
        {/* Dark mode toggle */}
        <button
          onClick={toggle}
          className="p-2 rounded-lg transition-colors hover:bg-white/5"
          title={isDark ? "Switch to light mode" : "Switch to dark mode"}
        >
          {isDark
            ? <Sun className="w-4 h-4 text-[var(--text-secondary)]" />
            : <Moon className="w-4 h-4 text-[var(--text-secondary)]" />
          }
        </button>

        {/* Notifications bell */}
        <div className="relative">
          <button
            id="notifications-btn"
            onClick={openNotifications}
            className="p-2 rounded-lg transition-colors hover:bg-white/5 relative"
          >
            <Bell className="w-4 h-4 text-[var(--text-secondary)]" />
            {unreadCount > 0 && (
              <span className="absolute top-1 right-1 w-2 h-2 bg-blue-500 rounded-full" />
            )}
          </button>

          {showNotifications && (
            <div
              className="absolute right-0 top-10 w-80 rounded-xl border shadow-2xl z-50 overflow-hidden"
              style={{ background: "var(--surface)", borderColor: "var(--border)" }}
            >
              <div className="px-4 py-3 border-b flex items-center justify-between" style={{ borderColor: "var(--border)" }}>
                <span className="text-sm font-semibold text-white">Notifications</span>
                <button onClick={() => setShowNotifications(false)} className="text-xs text-[var(--text-muted)]">✕</button>
              </div>
              <div className="max-h-72 overflow-y-auto divide-y" style={{ borderColor: "var(--border)" }}>
                {notifications.length === 0 ? (
                  <div className="px-4 py-6 text-center text-sm text-[var(--text-muted)]">No notifications</div>
                ) : notifications.map(n => (
                  <div key={n.id} className={`px-4 py-3 ${n.read ? "opacity-60" : ""}`}>
                    <div className="text-sm font-medium text-white">{n.title}</div>
                    <div className="text-xs text-[var(--text-muted)] mt-0.5 line-clamp-2">{n.message}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* User menu */}
        <div className="relative">
          <button
            id="user-menu-btn"
            onClick={() => setShowUserMenu(v => !v)}
            className="flex items-center gap-2 pl-2 pr-3 py-1.5 rounded-lg hover:bg-white/5 transition-colors"
          >
            <div className="w-7 h-7 rounded-full bg-gradient-to-br from-blue-500 to-purple-500 flex items-center justify-center text-xs font-bold text-white">
              {initials}
            </div>
            <div className="text-left hidden sm:block">
              <div className="text-xs font-medium text-white leading-tight">{user?.name ?? "Guest"}</div>
              <div className="text-[10px] text-[var(--text-muted)] capitalize">{user?.role?.replace("_", " ") ?? ""}</div>
            </div>
            <ChevronDown className="w-3 h-3 text-[var(--text-muted)]" />
          </button>

          {showUserMenu && (
            <div
              className="absolute right-0 top-10 w-48 rounded-xl border shadow-2xl z-50 overflow-hidden"
              style={{ background: "var(--surface)", borderColor: "var(--border)" }}
            >
              <Link href="/settings" className="flex items-center gap-2 px-4 py-3 text-sm text-[var(--text-secondary)] hover:bg-white/5 transition-colors">
                <Settings className="w-4 h-4" /> Settings
              </Link>
              <button
                onClick={logout}
                className="flex items-center gap-2 px-4 py-3 text-sm text-red-400 hover:bg-white/5 transition-colors w-full"
              >
                <LogOut className="w-4 h-4" /> Sign Out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
