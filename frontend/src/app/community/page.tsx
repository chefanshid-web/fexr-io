// frontend/src/app/community/page.tsx
"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import Logo from "@/components/Logo";
import { api, CommunityPost, UserResponse } from "@/lib/api";

export default function CommunityPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserResponse | null>(null);
  const [posts, setPosts] = useState<CommunityPost[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [successMsg, setSuccessMsg] = useState("");

  // Post creation modal state
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newCompany, setNewCompany] = useState("");
  const [newLocation, setNewLocation] = useState("");
  const [newDescription, setNewDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Analysis state
  const [analyzingId, setAnalyzingId] = useState<string | null>(null);

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }

    async function loadData() {
      try {
        const [me, communityPosts] = await Promise.all([
          api.getMe(),
          api.listCommunityPosts(),
        ]);
        setUser(me);
        setPosts(communityPosts);
      } catch (err: any) {
        const msg = err instanceof Error ? err.message : String(err);
        if (msg.includes("credentials") || msg.includes("token expired") || msg.includes("401")) {
          api.clearToken();
          router.replace("/login?expired=true");
          return;
        }
        setError(msg || "Failed to load community job posts.");
      } finally {
        setLoading(false);
      }
    }

    loadData();
  }, [router]);

  const [modalError, setModalError] = useState("");
  const redirectTimerRef = React.useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (redirectTimerRef.current) clearTimeout(redirectTimerRef.current);
    };
  }, []);

  const handleCreatePost = async (e: React.FormEvent) => {
    e.preventDefault();
    const titleClean = newTitle.trim();
    const companyClean = newCompany.trim();
    const descClean = newDescription.trim();
    if (titleClean.length < 2) {
      setModalError("Job title must be at least 2 characters.");
      return;
    }
    if (companyClean.length < 2) {
      setModalError("Company name must be at least 2 characters.");
      return;
    }
    if (descClean.length < 10) {
      setModalError("Job description must be at least 10 characters.");
      return;
    }

    setSubmitting(true);
    setModalError("");
    setError("");
    try {
      const created = await api.createCommunityPost({
        title: titleClean,
        company: companyClean,
        location: newLocation.trim() || undefined,
        description: descClean,
      });
      setPosts([created, ...posts]);
      setShowCreateModal(false);
      setNewTitle("");
      setNewCompany("");
      setNewLocation("");
      setNewDescription("");
      setSuccessMsg("Job post shared with the community successfully!");
      setTimeout(() => setSuccessMsg(""), 3500);
    } catch (err) {
      setModalError(err instanceof Error ? err.message : "Failed to share job post.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleInstantAnalyze = async (postId: string) => {
    setAnalyzingId(postId);
    setError("");
    let redirecting = false;
    try {
      const app = await api.analyzeCommunityPost(postId);
      const fitScore = app.job_fit_score ?? app.fit_score;
      const isScored =
        app.score_status !== "insufficient_data" &&
        typeof fitScore === "number" &&
        Number.isFinite(fitScore);
      setSuccessMsg(
        isScored
          ? `Job analyzed! Job Fit: ${Math.round(fitScore)}%. Redirecting to Dashboard...`
          : "Job analyzed! Score: Insufficient data. Redirecting to Dashboard..."
      );
      const updatedUser = await api.getMe();
      setUser(updatedUser);
      redirecting = true;
      redirectTimerRef.current = setTimeout(() => {
        router.push("/dashboard");
      }, 1500);
    } catch (err: any) {
      if (err?.message?.includes("402") || err?.message?.toLowerCase().includes("credit")) {
        setError("Insufficient credits (1 credit required to analyze). Please top up on the dashboard.");
      } else {
        setError(err instanceof Error ? err.message : "Failed to analyze community job.");
      }
    } finally {
      if (!redirecting) {
        setAnalyzingId(null);
      }
    }
  };

  const creditsLeft = user?.credits ?? 0;
  const hasSub = user?.subscription_tier === "pro_monthly";

  return (
    <div className="min-h-screen bg-gray-50 text-gray-900">
      {/* Top Navbar */}
      <header className="bg-white border-b border-gray-200 sticky top-0 z-40">
        <div className="max-w-6xl mx-auto px-4 h-16 flex items-center justify-between">
          <div className="flex items-center gap-6">
            <Link href="/dashboard" className="flex items-center gap-3">
              <Logo size="md" />
              <span className="text-xs bg-indigo-100 text-indigo-800 font-semibold px-2 py-0.5 rounded-full">
                Community
              </span>
            </Link>

            <nav className="flex items-center gap-4 text-xs font-semibold text-gray-600">
              <Link href="/dashboard" className="hover:text-gray-900 transition-colors">
                ← Back to Dashboard
              </Link>
            </nav>
          </div>

          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2 bg-blue-50 border border-blue-100 px-3 py-1.5 rounded-full text-xs font-semibold text-blue-700">
              {hasSub ? "Pro Unlimited" : `${creditsLeft} Credit${creditsLeft !== 1 ? "s" : ""} Available`}
            </div>

            <button
              onClick={() => setShowCreateModal(true)}
              className="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold shadow-xs transition-colors flex items-center gap-1.5"
            >
              <span>+</span> Share a Job
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-5xl mx-auto px-4 py-8 space-y-6">
        {/* Banner Messages */}
        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-xl text-xs flex justify-between items-center shadow-2xs">
            <span>{error}</span>
            <button onClick={() => setError("")} className="text-red-500 hover:text-red-800 font-bold ml-4">✕</button>
          </div>
        )}
        {successMsg && (
          <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 px-4 py-3 rounded-xl text-xs flex justify-between items-center shadow-2xs">
            <span>{successMsg}</span>
            <button onClick={() => setSuccessMsg("")} className="text-emerald-600 hover:text-emerald-900 font-bold ml-4">✕</button>
          </div>
        )}

        {/* Page Hero */}
        <div className="bg-white border border-gray-200 rounded-2xl p-6 shadow-2xs flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold text-gray-900">Community Job Board</h1>
            <p className="text-xs text-gray-500 mt-1 max-w-xl">
              Browse opportunities shared by candidates across the GCC and globally.
              Click <strong>&quot;Analyze with AI&quot;</strong> on any post to run Bot 3&apos;s match algorithm instantly without pasting the job description.
            </p>
          </div>
          <button
            onClick={() => setShowCreateModal(true)}
            className="px-4 py-2.5 bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 text-white rounded-xl text-xs font-semibold shadow-sm transition-all self-start md:self-auto flex items-center gap-1.5"
          >
            <span>📢</span> Post an Opportunity
          </button>
        </div>

        {/* Job Posts Feed */}
        {loading ? (
          <div className="text-center py-16 bg-white rounded-2xl border border-gray-200">
            <div className="inline-block animate-spin text-3xl mb-2">🌀</div>
            <p className="text-xs text-gray-500 font-medium">Loading community postings...</p>
          </div>
        ) : posts.length === 0 ? (
          <div className="text-center py-16 bg-white rounded-2xl border border-gray-200 p-8 space-y-4">
            <div className="text-4xl">💼</div>
            <h3 className="text-sm font-bold text-gray-900">No community jobs posted yet</h3>
            <p className="text-xs text-gray-500 max-w-md mx-auto">
              Be the first candidate to share an open job opportunity with the community!
            </p>
            <button
              onClick={() => setShowCreateModal(true)}
              className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold rounded-lg shadow-sm"
            >
              Share First Job
            </button>
          </div>
        ) : (
          <div className="space-y-4">
            {posts.map((post) => (
              <div
                key={post.id}
                className="bg-white border border-gray-200 rounded-2xl p-5 shadow-2xs hover:border-blue-200 transition-all space-y-3"
              >
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 mb-1 flex-wrap">
                      <span className="text-[10px] font-bold uppercase tracking-wider text-blue-700 bg-blue-50 px-2 py-0.5 rounded-full">
                        {post.company}
                      </span>
                      {post.location && (
                        <span className="text-[10px] text-gray-500 bg-gray-100 px-2 py-0.5 rounded-full flex items-center gap-1">
                          <span>📍</span> {post.location}
                        </span>
                      )}
                      <span className="text-[10px] text-gray-400">
                        {new Date(post.created_at).toLocaleDateString()}
                      </span>
                    </div>
                    <h2 className="text-base font-bold text-gray-900">{post.title}</h2>
                  </div>

                  {/* 1-Click Matcher Bot Analysis */}
                  <button
                    onClick={() => handleInstantAnalyze(post.id)}
                    disabled={analyzingId === post.id}
                    className="px-4 py-2 bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-700 hover:to-teal-700 disabled:from-emerald-400 disabled:to-teal-400 text-white rounded-xl text-xs font-bold shadow-xs transition-all flex items-center justify-center gap-1.5 self-start sm:self-center whitespace-nowrap"
                  >
                    {analyzingId === post.id ? (
                      <>
                        <span className="inline-block animate-spin">⏳</span> Analyzing Fit...
                      </>
                    ) : (
                      <>
                        <span>⚡</span> Analyze with AI
                      </>
                    )}
                  </button>
                </div>

                <p className="text-xs text-gray-600 leading-relaxed line-clamp-3 whitespace-pre-line bg-gray-50/50 p-3 rounded-xl border border-gray-100 font-mono text-[11px]">
                  {post.description}
                </p>
              </div>
            ))}
          </div>
        )}
      </main>

      {/* Share Job Modal */}
      {showCreateModal && (
        <div role="dialog" aria-modal="true" aria-label="Share a Job Posting" className="fixed inset-0 bg-black/50 backdrop-blur-xs flex items-center justify-center z-50 p-4 overflow-y-auto">
          <div className="bg-white rounded-2xl max-w-lg w-full max-h-[90vh] overflow-y-auto p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b border-gray-100 pb-3">
              <h3 className="text-base font-bold text-gray-900">Share a Job Posting</h3>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => {
                  setShowCreateModal(false);
                  setModalError("");
                }}
                className="text-gray-400 hover:text-gray-700 font-bold p-1"
              >
                ✕
              </button>
            </div>

            {modalError && (
              <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                {modalError}
              </div>
            )}

            <form onSubmit={handleCreatePost} className="space-y-3.5">
              <div>
                <label htmlFor="community-post-title" className="text-xs font-semibold text-gray-700 block mb-1">
                  Target Job Title *
                </label>
                <input
                  id="community-post-title"
                  name="title"
                  type="text"
                  minLength={2}
                  maxLength={255}
                  placeholder="e.g. Senior Backend Engineer"
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  required
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label htmlFor="community-post-company" className="text-xs font-semibold text-gray-700 block mb-1">
                    Company Name *
                  </label>
                  <input
                    id="community-post-company"
                    name="company"
                    type="text"
                    minLength={2}
                    placeholder="e.g. Careem / Tabby"
                    value={newCompany}
                    onChange={(e) => setNewCompany(e.target.value)}
                    required
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                  />
                </div>
                <div>
                  <label htmlFor="community-post-location" className="text-xs font-semibold text-gray-700 block mb-1">
                    Location
                  </label>
                  <input
                    id="community-post-location"
                    name="location"
                    type="text"
                    maxLength={150}
                    placeholder="e.g. Dubai, UAE / Remote"
                    value={newLocation}
                    onChange={(e) => setNewLocation(e.target.value)}
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg text-xs focus:ring-2 focus:ring-blue-600 outline-none"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="community-post-desc" className="text-xs font-semibold text-gray-700 block mb-1">
                  Job Description / Requirements *
                </label>
                <textarea
                  id="community-post-desc"
                  name="description"
                  rows={6}
                  minLength={10}
                  placeholder="Paste the full job description or key requirements here..."
                  value={newDescription}
                  onChange={(e) => setNewDescription(e.target.value)}
                  required
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg text-xs focus:ring-2 focus:ring-blue-600 outline-none font-mono text-[11px]"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-gray-100">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="px-4 py-2 border border-gray-300 hover:bg-gray-50 text-gray-700 rounded-lg text-xs font-semibold transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-5 py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-lg text-xs font-semibold shadow-xs transition-colors flex items-center gap-1.5"
                >
                  {submitting ? "Posting..." : "Share with Community"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

