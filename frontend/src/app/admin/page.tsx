// frontend/src/app/admin/page.tsx
"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Logo from "@/components/Logo";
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
  const [newAdminEmail, setNewAdminEmail] = useState("");
  const [managingAdmin, setManagingAdmin] = useState(false);
  const [adminToast, setAdminToast] = useState<string | null>(null);
  const [adminError, setAdminError] = useState<string | null>(null);

  const isSuperAdmin = Boolean(
    currentUser?.is_super_admin || currentUser?.email?.toLowerCase() === "chefanshid@gmail.com"
  );

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }

    async function loadData() {
      try {
        const me = await api.getMe();
        if (!me.is_admin && !me.is_super_admin && me.role !== "admin") {
          router.replace("/dashboard");
          return;
        }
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
  }, [router]);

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
    setAdminError(null);
    try {
      const updated = await api.adminUpdateUser(userId, { is_admin: true });
      setUsers((prev) =>
        prev.map((u) => (u.id === userId ? { ...u, is_admin: updated.is_admin, role: updated.role } : u))
      );
      setAdminToast(`Granted admin access to ${updated.email}.`);
      setTimeout(() => setAdminToast(null), 5000);
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : "Failed to promote user to admin.");
    }
  };

  const handleGrantAdminByEmail = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetEmail = newAdminEmail.trim().toLowerCase();
    if (!targetEmail) return;
    setAdminError(null);
    setManagingAdmin(true);
    try {
      const updated = await api.adminPromoteByEmail(targetEmail);
      setUsers((prev) => {
        const exists = prev.some((u) => u.id === updated.id);
        return exists
          ? prev.map((u) => (u.id === updated.id ? { ...u, ...updated } : u))
          : [updated, ...prev];
      });
      setNewAdminEmail("");
      setAdminToast(`Granted Admin privileges to ${updated.email}.`);
      setTimeout(() => setAdminToast(null), 5000);
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : "Failed to grant admin role.");
    } finally {
      setManagingAdmin(false);
    }
  };

  const handleRemoveAdmin = async (userId: string, email: string) => {
    setAdminError(null);
    setManagingAdmin(true);
    try {
      const updated = await api.adminRemoveAdmin(userId);
      setUsers((prev) =>
        prev.map((u) => (u.id === userId ? { ...u, ...updated, is_admin: false, role: "user" } : u))
      );
      setAdminToast(`Removed Admin privileges from ${email}.`);
      setTimeout(() => setAdminToast(null), 5000);
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : "Failed to remove admin.");
    } finally {
      setManagingAdmin(false);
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
            <Logo size="md" variant="light" />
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

        {/* Super-Admin Manage Admins (God Mode) Panel */}
        {isSuperAdmin && (
          <section className="bg-slate-900 text-white rounded-3xl border border-slate-800 shadow-lg p-6 space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-[10px] font-black uppercase tracking-wider bg-red-600 text-white px-2.5 py-0.5 rounded-full">
                    God Mode Exclusive
                  </span>
                  <h2 className="text-base font-extrabold tracking-tight">Manage Admins (God Mode)</h2>
                </div>
                <p className="text-xs text-slate-400 mt-1">
                  Grant or revoke Admin privileges across FLEXIR.AI. Secondary admins get unlimited free unlocks but cannot add or remove other admins.
                </p>
              </div>
            </div>

            {adminError && (
              <div className="bg-red-950/70 border border-red-700 text-red-200 px-4 py-2.5 rounded-xl text-xs flex items-center justify-between">
                <span>{adminError}</span>
                <button onClick={() => setAdminError(null)} className="font-bold ml-3 cursor-pointer">Close</button>
              </div>
            )}

            {adminToast && (
              <div className="bg-emerald-950/70 border border-emerald-700 text-emerald-200 px-4 py-2.5 rounded-xl text-xs flex items-center justify-between">
                <span>{adminToast}</span>
                <button onClick={() => setAdminToast(null)} className="font-bold ml-3 cursor-pointer">Close</button>
              </div>
            )}

            <form onSubmit={handleGrantAdminByEmail} className="flex flex-col sm:flex-row gap-3">
              <input
                type="email"
                required
                placeholder="Enter email address to grant Admin role (e.g. partner@gmail.com)"
                value={newAdminEmail}
                onChange={(e) => setNewAdminEmail(e.target.value)}
                className="flex-1 px-4 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-xs text-white placeholder-slate-500 outline-none focus:ring-2 focus:ring-red-500"
              />
              <button
                type="submit"
                disabled={managingAdmin || !newAdminEmail.includes("@")}
                className="px-5 py-2.5 bg-red-600 hover:bg-red-700 disabled:bg-red-900 disabled:text-slate-400 text-white rounded-xl text-xs font-bold transition-all cursor-pointer whitespace-nowrap"
              >
                {managingAdmin ? "Updating..." : "Make Admin"}
              </button>
            </form>

            <div className="space-y-2">
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                Active Admin Accounts ({users.filter((u) => u.is_admin).length})
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {users
                  .filter((u) => u.is_admin)
                  .map((adm) => {
                    const isOwner = Boolean(adm.is_super_admin || adm.email.toLowerCase() === "chefanshid@gmail.com");
                    return (
                      <div
                        key={adm.id}
                        className="flex items-center justify-between gap-3 bg-slate-950/80 border border-slate-800 px-4 py-3 rounded-2xl"
                      >
                        <div className="min-w-0">
                          <div className="text-xs font-bold text-white truncate">{adm.email}</div>
                          <span
                            className={`text-[10px] font-bold px-2 py-0.5 rounded-full inline-block mt-1 ${
                              isOwner
                                ? "bg-amber-500/20 text-amber-300 border border-amber-500/40"
                                : "bg-blue-500/20 text-blue-300 border border-blue-500/40"
                            }`}
                          >
                            {isOwner ? "Super-Admin (Owner)" : "Secondary Admin"}
                          </span>
                        </div>
                        {!isOwner && (
                          <button
                            type="button"
                            disabled={managingAdmin}
                            onClick={() => handleRemoveAdmin(adm.id, adm.email)}
                            className="px-3 py-1.5 bg-red-950 hover:bg-red-900 text-red-300 border border-red-800 rounded-xl text-xs font-bold transition-all cursor-pointer shrink-0"
                          >
                            Remove Admin
                          </button>
                        )}
                      </div>
                    );
                  })}
              </div>
            </div>
          </section>
        )}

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
                {filteredUsers.map((u) => {
                  const rowIsSuper = Boolean(u.is_super_admin || u.email.toLowerCase() === "chefanshid@gmail.com");
                  return (
                    <tr
                      key={u.id}
                      className={`transition-colors ${
                        u.flashedGreen ? "bg-emerald-100/70" : "hover:bg-gray-50"
                      }`}
                    >
                      <td className="py-3.5 px-5 font-semibold text-gray-900">{u.email}</td>
                      <td className="py-3.5 px-4">
                        {rowIsSuper ? (
                          <span className="text-[10px] font-bold text-red-900 bg-red-100 border border-red-200 px-2 py-0.5 rounded-full inline-flex items-center gap-1">
                            Super-Admin
                          </span>
                        ) : u.is_admin ? (
                          <span className="text-[10px] font-bold text-amber-900 bg-amber-100 border border-amber-200 px-2 py-0.5 rounded-full inline-flex items-center gap-1">
                            Admin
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
                        {(!rowIsSuper || isSuperAdmin) && (
                          <button
                            onClick={() => handleAddCredits(u.id)}
                            className="px-2.5 py-1.5 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 rounded-lg text-xs font-bold hover:scale-105 active:scale-95 transition-all cursor-pointer"
                          >
                            +100 Credits
                          </button>
                        )}
                        {isSuperAdmin && !u.is_admin && (
                          <button
                            onClick={() => handlePromoteAdmin(u.id)}
                            className="px-2.5 py-1.5 bg-purple-50 hover:bg-purple-100 text-purple-800 border border-purple-200 rounded-lg text-xs font-bold hover:scale-105 active:scale-95 transition-all cursor-pointer"
                          >
                            Promote to Admin
                          </button>
                        )}
                        {isSuperAdmin && u.is_admin && !rowIsSuper && (
                          <button
                            onClick={() => handleRemoveAdmin(u.id, u.email)}
                            className="px-2.5 py-1.5 bg-red-50 hover:bg-red-100 text-red-800 border border-red-200 rounded-lg text-xs font-bold hover:scale-105 active:scale-95 transition-all cursor-pointer"
                          >
                            Remove Admin
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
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

