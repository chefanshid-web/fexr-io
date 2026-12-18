// frontend/src/app/recruiter/onboarding/page.tsx
"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Logo from "@/components/Logo";
import { api, RecruiterProfileUpsert } from "@/lib/api";

const COMPANY_SIZES = [
  "1-10",
  "11-50",
  "51-200",
  "201-500",
  "501-1000",
  "1000+",
];

const INPUT_CLASS =
  "w-full rounded-xl border border-white/10 bg-black/30 px-3.5 py-2.5 text-xs text-white placeholder-mist-600 outline-none transition-colors focus:border-cyan-400/60 focus:ring-2 focus:ring-cyan-400/20";

const EMPTY_FORM: RecruiterProfileUpsert = {
  company_name: "",
  company_website: "",
  industry: "",
  company_size: "",
  location: "",
  about: "",
  logo_url: "",
  contact_email: "",
  contact_phone: "",
};

export default function RecruiterOnboardingPage() {
  const router = useRouter();
  const [form, setForm] = useState<RecruiterProfileUpsert>(EMPTY_FORM);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!api.isAuthenticated()) {
      router.replace("/login");
      return;
    }

    async function load() {
      try {
        const me = await api.getRecruiterMe();
        if (me.profile) {
          setForm({
            company_name: me.profile.company_name || "",
            company_website: me.profile.company_website || "",
            industry: me.profile.industry || "",
            company_size: me.profile.company_size || "",
            location: me.profile.location || "",
            about: me.profile.about || "",
            logo_url: me.profile.logo_url || "",
            contact_email: me.profile.contact_email || "",
            contact_phone: me.profile.contact_phone || "",
          });
        }
      } catch (err: any) {
        const msg = err instanceof Error ? err.message : String(err);
        if (msg.includes("credentials") || msg.includes("401")) {
          api.clearToken();
          router.replace("/login?expired=true");
          return;
        }
        if (!msg.toLowerCase().includes("not found")) {
          setError(msg || "Could not load your existing company profile.");
        }
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [router]);

  const update = (key: keyof RecruiterProfileUpsert, value: string) =>
    setForm((prev) => ({ ...prev, [key]: value }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (form.company_name.trim().length < 2) {
      setError("Please enter your company name (at least 2 characters).");
      return;
    }
    setSaving(true);
    try {
      await api.onboardRecruiter({
        company_name: form.company_name.trim(),
        company_website: form.company_website?.trim() || null,
        industry: form.industry?.trim() || null,
        company_size: form.company_size?.trim() || null,
        location: form.location?.trim() || null,
        about: form.about?.trim() || null,
        logo_url: form.logo_url?.trim() || null,
        contact_email: form.contact_email?.trim() || null,
        contact_phone: form.contact_phone?.trim() || null,
      });
      router.push("/recruiter");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save your company profile.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <main className="aurora-shell font-tech min-h-screen overflow-x-hidden pb-16 selection:bg-cyan-400/30 selection:text-white">
      <header className="sticky top-0 z-30 border-b hairline bg-[#05070d]/80 backdrop-blur-xl">
        <div className="mx-auto flex max-w-4xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <Link href="/recruiter" aria-label="Recruiter workspace">
            <Logo size="sm" variant="light" />
          </Link>
          <Link href="/recruiter" className="aurora-ghost text-xs">
            Back to workspace
          </Link>
        </div>
        <div className="h-px w-full bg-gradient-to-r from-transparent via-cyan-400/40 to-transparent" />
      </header>

      <div className="relative mx-auto mt-10 max-w-2xl px-4 sm:px-6">
        <div className="glass rounded-3xl p-6 sm:p-8">
          <div className="mb-6 space-y-1.5">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-400/30 bg-cyan-400/10 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-[0.16em] text-cyan-200">
              Employer setup
            </span>
            <h1 className="text-2xl font-black tracking-tight text-white">
              Set up your <span className="aurora-text">company profile</span>
            </h1>
            <p className="text-xs text-mist-400">
              Post jobs and manage your candidate pipeline. Revealing candidate contacts costs 1 contact credit
              each — no subscription required.
            </p>
          </div>

          {error && (
            <div className="mb-5 flex items-center justify-between rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
              <span>{error}</span>
              <button type="button" onClick={() => setError("")} className="ml-3 font-bold text-rose-100">
                Close
              </button>
            </div>
          )}

          {loading ? (
            <div className="flex items-center justify-center gap-2.5 py-16 text-xs font-semibold text-cyan-300">
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-cyan-400 border-t-transparent" />
              Loading your company profile...
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-5">
              <Field label="Company name" required>
                <input
                  type="text"
                  value={form.company_name}
                  onChange={(e) => update("company_name", e.target.value)}
                  placeholder="Acme Talent LLC"
                  className={INPUT_CLASS}
                />
              </Field>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <Field label="Website">
                  <input
                    type="url"
                    value={form.company_website || ""}
                    onChange={(e) => update("company_website", e.target.value)}
                    placeholder="https://acme.com"
                    className={INPUT_CLASS}
                  />
                </Field>
                <Field label="Industry">
                  <input
                    type="text"
                    value={form.industry || ""}
                    onChange={(e) => update("industry", e.target.value)}
                    placeholder="Technology / Real Estate / Hospitality"
                    className={INPUT_CLASS}
                  />
                </Field>
                <Field label="Company size">
                  <select
                    value={form.company_size || ""}
                    onChange={(e) => update("company_size", e.target.value)}
                    className={INPUT_CLASS}
                  >
                    <option value="" className="bg-ink-900">
                      Select headcount
                    </option>
                    {COMPANY_SIZES.map((size) => (
                      <option key={size} value={size} className="bg-ink-900">
                        {size} employees
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Location">
                  <input
                    type="text"
                    value={form.location || ""}
                    onChange={(e) => update("location", e.target.value)}
                    placeholder="Dubai, UAE"
                    className={INPUT_CLASS}
                  />
                </Field>
                <Field label="Contact email">
                  <input
                    type="email"
                    value={form.contact_email || ""}
                    onChange={(e) => update("contact_email", e.target.value)}
                    placeholder="hiring@acme.com"
                    className={INPUT_CLASS}
                  />
                </Field>
                <Field label="Contact phone">
                  <input
                    type="tel"
                    value={form.contact_phone || ""}
                    onChange={(e) => update("contact_phone", e.target.value)}
                    placeholder="+971 50 000 0000"
                    className={INPUT_CLASS}
                  />
                </Field>
              </div>

              <Field label="About the company">
                <textarea
                  value={form.about || ""}
                  onChange={(e) => update("about", e.target.value)}
                  rows={4}
                  placeholder="Tell candidates what your team builds and the kind of people you hire."
                  className={`${INPUT_CLASS} resize-none`}
                />
              </Field>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t hairline pt-5">
                <p className="text-[11px] text-mist-500">You can update these details any time.</p>
                <button type="submit" disabled={saving} className="aurora-cta text-xs shine">
                  {saving ? "Saving..." : "Save & open workspace"}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </main>
  );
}

function Field({
  label,
  required,
  children,
}: {
  label: string;
  required?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label className="block text-[11px] font-bold uppercase tracking-wide text-mist-400">
        {label}
        {required && <span className="ml-1 text-cyan-300">*</span>}
      </label>
      {children}
    </div>
  );
}
