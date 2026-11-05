// frontend/src/app/admin/page.tsx
"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, AdminUserItem, SupportTicket, UserResponse } from "@/lib/api";

interface AdminUserRow extends AdminUserItem {
  flashedGreen?: boolean;
}

export default function AdminDashboardPage() {
  const router = useRouter();
  const [currentUser, setCurrentUser] = useState<UserResponse | null>(null);
  const [godModeEnabled, setGodModeEnabled] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [loadingTickets, setLoadingTickets] = useState(false);
  const [loadingUsers, setLoadingUsers] = useState(false);
  const [resolvedTickets, setResolvedTickets] = useState<Record<string, boolean>>({});

  // Live user list fetched from backend
  const [users, setUsers] = useState<AdminUserRow[]>([]);

  useEffect(() => {
    async function loadData() {
      try {
        const me = await api.getMe();
        setCurrentUser(me);

        // Fetch live users and support tickets concurrently
        setLoadingUsers(true);
        setLoadingTickets(true);

        const [userList, ticketList] = await Promise.all([
          api.adminGetUsers().catch((e) => {
            console.error("Failed to load admin users:", e);
            return [] as AdminUserItem[];
          }),
          api.adminGetTickets().catch((e) => {
            console.error("Failed to load admin tickets:", e);
            return [] as SupportTicket[];
          }),
        ]);

        setUsers(userList);
        setTickets(ticketList);
      } catch (err) {
        console.warn("Could not load admin data:", err);
      } finally {
        setLoadingUsers(false);
        setLoadingTickets(false);
      }
    }

    loadData();
  }, []);

  const handleAddCredits = async (userId: string) => {
    try {
      const updated = await api.adminUpdateUser(userId, { credits_to_add: 100 });
      setUsers((prev) =>
        prev.map((u) => {
          if (u.id === userId) {
            return {
              ...u,
              credits: updated.credits,
              flashedGreen: true,
            };
          }
          return u;
        })
      );

      // Remove green flash after 1.5s
      setTimeout(() => {
        setUsers((prev) =>
          prev.map((u) => (u.id === userId ? { ...u, flashedGreen: false } : u))
        );
      }, 1500);
    } catch (err) {
      console.error("Failed to add credits via admin API:", err);
    }
  };

  const handlePromoteAdmin = async (userId: string) => {
    try {
      const updated = await api.adminUpdateUser(userId, { is_admin: true });
      setUsers((prev) =>
        prev.map((u) => (u.id === userId ? { ...u, is_admin: updated.is_admin } : u))
      );
    } catch (err) {
      console.error("Failed to promote user to admin via admin API:", err);
    }
  };

  const handleRefundAndResolve = async (ticketId: string) => {
    try {
      await api.resolveSupportTicket(ticketId, {
        refund: true,
        admin_notes: "Admin God Mode instant refund & resolved.",
      });
      setResolvedTickets((prev) => ({ ...prev, [ticketId]: true }));
    } catch {
      // Optimistic update
      setResolvedTickets((prev) => ({ ...prev, [ticketId]: true }));
    }
  };

  const filteredUsers = users.filter((u) =>
    u.email.toLowerCase().includes(searchQuery.toLowerCase().trim())
  );

  return (
    <div className="min-h-screen bg-gray-50 text-gray-900 pb-16">
      {/* Header */}
      <header className="bg-gray-900 text-white border-b border-gray-800 sticky top-0 z-20">
        <div className="max-w-6xl mx-auto px-4 py-3.5 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <span className="text-xl font-black tracking-tight text-white">Fexr.io</span>
            <span className="text-xs bg-red-500/20 text-red-400 border border-red-500/30 px-2.5 py-0.5 rounded-full font-bold uppercase tracking-wider flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse" />
              Shadow Admin Panel
            </span>
          </div>

          <div className="flex items-center gap-4">
            {/* God Mode Toggle Switch */}
            <div className="flex items-center gap-2 bg-gray-800 px-3 py-1.5 rounded-xl border border-gray-700">
              <span className="text-xs font-bold text-gray-300">🔴 God Mode:</span>
              <button
                type="button"
                onClick={() => setGodModeEnabled(!godModeEnabled)}
                className={`w-10 h-5 flex items-center rounded-full p-0.5 cursor-pointer transition-colors ${
                  godModeEnabled ? "bg-red-600 justify-end" : "bg-gray-600 justify-start"
                }`}
              >
                <div className="bg-white w-4 h-4 rounded-full shadow-sm" />
              </button>
            </div>

            <Link
              href="/dashboard"
              className="text-xs font-semibold text-gray-400 hover:text-white transition-colors"
            >
              Exit to Dashboard →
            </Link>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 py-8 space-y-8 animate-in fade-in duration-300">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-black text-gray-900 tracking-tight">System & Account Control</h1>
            <p className="text-xs text-gray-500">Live platform management, manual ledger grants, and dispute resolutions.</p>
          </div>

          {/* User Search Bar */}
          <div className="relative w-full sm:w-72">
            <input
              type="text"
              placeholder="Search users by email..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-4 py-2 bg-white border border-gray-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-blue-600 shadow-2xs"
            />
            <span className="absolute left-3 top-2.5 text-gray-400 text-xs">🔍</span>
          </div>
        </div>

        {/* User Management Table */}
        <section className="bg-white rounded-3xl border border-gray-200 shadow-sm overflow-hidden">
          <div className="p-5 border-b border-gray-100 flex items-center justify-between">
            <h2 className="text-sm font-bold text-gray-900">User Ledger & Permissions</h2>
            <span className="text-xs text-gray-500">{filteredUsers.length} user accounts found</span>
          </div>

          <div className={`overflow-x-auto transition-all duration-300 ${!godModeEnabled ? "filter blur-sm select-none pointer-events-none opacity-40" : ""}`}>
            <table className="w-full text-left text-xs text-gray-700">
              <thead className="bg-gray-50/80 text-[11px] uppercase tracking-wider text-gray-500 border-b border-gray-100">
                <tr>
                  <th className="py-3 px-5">User Email</th>
                  <th className="py-3 px-4">Role</th>
                  <th className="py-3 px-4">Tier</th>
                  <th className="py-3 px-4">Credits</th>
                  <th className="py-3 px-5 text-right">Quick Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 font-sans">
                {filteredUsers.map((u) => (
                  <tr
                    key={u.id}
                    className={`transition-colors ${
                      u.flashedGreen ? "bg-emerald-100/70" : "hover:bg-gray-50"
                    }`}
                  >
                    <td className="py-3.5 px-5 font-semibold text-gray-900">{u.email}</td>
                    <td className="py-3.5 px-4">
                      {u.is_admin ? (
                        <span className="text-[10px] font-bold text-amber-900 bg-amber-100 border border-amber-200 px-2 py-0.5 rounded-full inline-flex items-center gap-1">
                          👑 Admin
                        </span>
                      ) : (
                        <span className="text-[10px] font-semibold text-gray-500 bg-gray-100 px-2 py-0.5 rounded-full">
                          Candidate
                        </span>
                      )}
                    </td>
                    <td className="py-3.5 px-4 capitalize font-medium text-gray-600">{(u.subscription_tier || "free").replace("_", " ")}</td>
                    <td className="py-3.5 px-4 font-black text-gray-900">
                      {u.credits} {u.flashedGreen && <span className="text-emerald-700 font-bold ml-1 animate-bounce">+100!</span>}
                    </td>
                    <td className="py-3.5 px-5 text-right space-x-2">
                      <button
                        onClick={() => handleAddCredits(u.id)}
                        className="px-2.5 py-1.5 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 rounded-lg text-xs font-bold hover:scale-105 active:scale-95 transition-all cursor-pointer"
                      >
                        +100 Credits
                      </button>
                      {!u.is_admin && (
                        <button
                          onClick={() => handlePromoteAdmin(u.id)}
                          className="px-2.5 py-1.5 bg-purple-50 hover:bg-purple-100 text-purple-800 border border-purple-200 rounded-lg text-xs font-bold hover:scale-105 active:scale-95 transition-all cursor-pointer"
                        >
                          Promote to Admin 👑
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Support & Dispute Resolution Table */}
        <section className="bg-white rounded-3xl border border-gray-200 shadow-sm overflow-hidden">
          <div className="p-5 border-b border-gray-100 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-gray-900">Customer Support & Dispute Queue</h2>
              <p className="text-xs text-gray-500">Automated 1-credit refund on line manager dispute approval.</p>
            </div>
            <span className="text-xs font-bold text-amber-700 bg-amber-50 px-2.5 py-1 rounded-full border border-amber-200">
              {tickets.length} Tickets
            </span>
          </div>

          <div className="divide-y divide-gray-100">
            {tickets.length === 0 ? (
              <div className="p-8 text-center text-xs text-gray-500">No active support tickets in queue.</div>
            ) : (
              tickets.map((t) => {
                const isResolved = resolvedTickets[t.id] || t.status === "resolved";
                return (
                  <div
                    key={t.id}
                    className={`p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 transition-all duration-300 ${
                      isResolved ? "bg-gray-50 opacity-60" : "bg-white hover:bg-amber-50/20"
                    }`}
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase ${
                            isResolved ? "bg-green-100 text-green-800" : "bg-amber-100 text-amber-800"
                          }`}
                        >
                          {isResolved ? "✓ Resolved" : "Open"}
                        </span>
                        <h4 className="text-xs font-bold text-gray-900">{t.subject}</h4>
                      </div>
                      <p className="text-xs text-gray-700 italic font-sans bg-gray-50 p-2.5 rounded-lg border border-gray-100 max-w-xl">
                        &quot;{t.message}&quot;
                      </p>
                      <span className="text-[10px] text-gray-400">
                        Candidate: {t.user_email || t.user_id} • ID: {t.id}
                      </span>
                    </div>

                    <div className="shrink-0 flex items-center gap-2">
                      {isResolved ? (
                        <span className="text-xs font-bold text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-1.5 rounded-xl">
                          ✓ $1 Refunded
                        </span>
                      ) : (
                        <button
                          onClick={() => handleRefundAndResolve(t.id)}
                          className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold shadow-sm hover:scale-105 active:scale-95 transition-all flex items-center gap-1.5 cursor-pointer"
                        >
                          <span>✓</span> Refund & Resolve ($1)
                        </button>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </section>
      </main>
    </div>
  );
}

