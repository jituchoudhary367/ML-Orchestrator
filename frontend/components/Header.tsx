"use client";

import Link from "next/link";
import { useEffect, useState, useRef } from "react";
import { Bell, Search, LogOut, Settings, ChevronDown, User } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { api } from "@/lib/api";
import { useEventStore } from "@/lib/stores/useEventStore";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export function Header() {
  const { user, logout, isTeamLead } = useAuth();
  const [unreadCount, setUnreadCount] = useState(0);
  const [showUserMenu, setShowUserMenu] = useState(false);
  const [showNotifications, setShowNotifications] = useState(false);
  const [notifications, setNotifications] = useState<{ id: string; title: string; message: string; read: boolean }[]>([]);
  const [sseConnected, setSseConnected] = useState(false);
  
  const userMenuRef = useRef<HTMLDivElement>(null);
  const notifMenuRef = useRef<HTMLDivElement>(null);

  // Close dropdowns when clicking outside
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (userMenuRef.current && !userMenuRef.current.contains(event.target as Node)) {
        setShowUserMenu(false);
      }
      if (notifMenuRef.current && !notifMenuRef.current.contains(event.target as Node)) {
        setShowNotifications(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  useEffect(() => {
    if (!user) return;
    api.getUnreadCount()
      .then(r => setUnreadCount(r.count))
      .catch(() => {});

    const unsub = useEventStore.getState().subscribe("notification.created", (e) => {
      setUnreadCount(prev => prev + 1);
      if (showNotifications) {
        setNotifications(prev => [{
          id: e.event_id,
          title: e.payload.title || "Notification",
          message: e.payload.message || "",
          read: false,
        }, ...prev]);
      }
    });

    const unsubConn = useEventStore.getState().subscribe("__connected__" as never, () => setSseConnected(true));
    setSseConnected(true);

    return () => { unsub(); unsubConn?.(); };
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
    ? user.name.split(" ").map((n: string) => n[0]).join("").toUpperCase().slice(0, 2)
    : <User className="w-4 h-4" />;

  return (
    <header className="h-16 flex items-center gap-4 px-6 shrink-0 bg-[#0A0A0A] border-b border-white/10 z-30 relative">
      {/* Search */}
      <div className="flex-1 max-w-md relative group">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-white/30 group-focus-within:text-orange-500 transition-colors" />
        <input
          placeholder="Search projects, models, datasets..."
          className="w-full pl-10 pr-4 py-2 text-sm rounded-md border border-white/10 bg-white/5 text-white/90 outline-none focus:border-orange-500/50 focus:bg-white/10 transition-all placeholder:text-white/30 shadow-inner"
        />
        <div className="absolute right-3 top-1/2 -translate-y-1/2 flex items-center gap-1">
          <kbd className="hidden sm:inline-flex items-center gap-1 px-1.5 py-0.5 rounded border border-white/10 bg-white/5 font-mono text-[0.65rem] text-white/40">
            <span className="text-xs">⌘</span>K
          </kbd>
        </div>
      </div>

      <div className="flex items-center gap-3 ml-auto">
        {/* Live indicator */}
        {user && (
          <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/20">
            <div className="w-2 h-2 rounded-full bg-emerald-500 pulse-dot shadow-[0_0_8px_rgba(16,185,129,0.4)]" />
            <span className="font-mono text-[0.65rem] uppercase tracking-widest text-emerald-500 font-semibold">
              Live State
            </span>
          </div>
        )}

        {/* Notifications */}
        <div className="relative" ref={notifMenuRef}>
          <Button
            variant="ghost"
            size="icon"
            onClick={openNotifications}
            className="relative h-10 w-10 text-white/50 hover:text-white hover:bg-white/5 rounded-full"
          >
            <Bell className="w-5 h-5" />
            {unreadCount > 0 && (
              <span className="absolute top-2 right-2 w-2.5 h-2.5 rounded-full bg-orange-500 border-2 border-[#0A0A0A]" />
            )}
          </Button>

          {showNotifications && (
            <div className="absolute right-0 top-12 w-80 rounded-lg border border-white/10 shadow-2xl z-50 overflow-hidden bg-[#111112] animate-in slide-in-from-top-2 zoom-in-95">
              <div className="px-5 py-3 flex items-center justify-between border-b border-white/10 bg-white/[0.02]">
                <span className="text-sm font-semibold text-white/90">
                  Notifications
                </span>
                <Badge variant="secondary" className="font-mono">{notifications.length}</Badge>
              </div>
              <div className="max-h-[300px] overflow-y-auto">
                {notifications.length === 0 ? (
                  <div className="px-5 py-8 text-center text-sm text-white/40 flex flex-col items-center">
                    <Bell className="w-8 h-8 mb-2 opacity-20" />
                    No new notifications
                  </div>
                ) : notifications.map(n => (
                  <div
                    key={n.id}
                    className={cn(
                      "px-5 py-3 border-b border-white/5 last:border-0 hover:bg-white/[0.02] transition-colors cursor-pointer",
                      n.read ? "opacity-60" : "bg-orange-500/[0.02]"
                    )}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className={cn("text-sm font-medium", n.read ? "text-white/70" : "text-white/90")}>{n.title}</div>
                      {!n.read && <div className="w-2 h-2 rounded-full bg-orange-500 mt-1.5 shrink-0" />}
                    </div>
                    <div className="text-xs mt-1 text-white/50 line-clamp-2">{n.message}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="w-px h-6 bg-white/10 hidden sm:block mx-1" />

        {/* User menu */}
        <div className="relative" ref={userMenuRef}>
          <button
            onClick={() => setShowUserMenu(v => !v)}
            className="flex items-center gap-3 px-2 py-1.5 rounded-full transition-colors hover:bg-white/5 focus:outline-none focus:ring-2 focus:ring-orange-500/50"
          >
            <div className="w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold shrink-0 bg-orange-500/10 text-orange-500 border border-orange-500/20">
              {initials}
            </div>
            <div className="hidden sm:flex flex-col items-start mr-1">
              <span className="text-xs font-semibold text-white/90">
                {user?.name ?? "Guest User"}
              </span>
              <span className="text-[0.65rem] text-white/40 font-mono">
                {isTeamLead ? "Team Lead" : "Data Scientist"}
              </span>
            </div>
            <ChevronDown className="w-4 h-4 text-white/30 hidden sm:block" />
          </button>

          {showUserMenu && (
            <div className="absolute right-0 top-12 w-56 rounded-lg border border-white/10 shadow-2xl z-50 overflow-hidden bg-[#111112] animate-in slide-in-from-top-2 zoom-in-95">
              <div className="px-4 py-3 border-b border-white/10 bg-white/[0.02] sm:hidden">
                <div className="text-sm font-semibold text-white/90">{user?.name ?? "Guest"}</div>
                <div className="text-xs text-white/40">{user?.email ?? ""}</div>
              </div>
              <div className="p-1">
                <Link
                  href="/settings"
                  className="flex items-center gap-2.5 px-3 py-2 text-sm text-white/70 hover:text-white hover:bg-white/10 rounded-md transition-colors"
                  onClick={() => setShowUserMenu(false)}
                >
                  <Settings className="w-4 h-4" /> Account Settings
                </Link>
                <div className="my-1 border-t border-white/10 mx-1" />
                <button
                  onClick={() => { logout(); setShowUserMenu(false); }}
                  className="flex items-center gap-2.5 px-3 py-2 text-sm text-red-400 hover:text-red-300 hover:bg-red-500/10 rounded-md transition-colors w-full text-left"
                >
                  <LogOut className="w-4 h-4" /> Sign Out
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
