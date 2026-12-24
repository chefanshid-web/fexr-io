"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import Logo from "@/components/Logo";
import PublicFooter from "@/components/PublicFooter";
import { api, GratuitySalaryEstimateResponse } from "@/lib/api";

const POPULAR_ROLES = [
  "Software Engineer",
  "Product Manager",
  "Senior Financial Accountant",
  "Registered Nurse",
  "Civil / MEP Project Engineer",
  "Sales & Growth Manager",
  "Operations & Supply Chain Lead",
  "Executive Chef",
];

const GCC_COUNTRIES = [
  { code: "AE", label: "United Arab Emirates (AE)" },
  { code: "SA", label: "Saudi Arabia (SA)" },
  { code: "QA", label: "Qatar (QA)" },
  { code: "KW", label: "Kuwait (KW)" },
  { code: "BH", label: "Bahrain (BH)" },
  { code: "OM", label: "Oman (OM)" },
];

export default function UaeCareerToolsPage() {
  const [basicSalary, setBasicSalary] = useState("10000");
  const [yearsService, setYearsService] = useState("3.5");
  const [contractType, setContractType] = useState("limited");
  const [targetRole, setTargetRole] = useState("Operations & Supply Chain Lead");
  const [targetCountry, setTargetCountry] = useState("AE");
  const [experienceLevel, setExperienceLevel] = useState("mid");
  const [serverResult, setServerResult] = useState<GratuitySalaryEstimateResponse | null>(null);
  const [serverError, setServerError] = useState("");
  const [loading, setLoading] = useState(false);
  const [isAuthed, setIsAuthed] = useState(false);

  useEffect(() => {
    setIsAuthed(api.isAuthenticated());
  }, []);

  // Instant client calculation matching UAE Federal Decree-Law No. 33 of 2021
  const instantEstimate = useMemo(() => {
    const basic = Math.max(0, Number(basicSalary) || 0);
    const years = Math.max(0, Number(yearsService) || 0);
    const daily = basic > 0 ? basic / 30 : 0;
    if (years < 1 || basic <= 0) {
      return {
        daily: Math.round(daily * 100) / 100,
        firstFive: 0,
        postFive: 0,
        total: 0,
        capped: false,
      };
    }
    const firstFiveYears = Math.min(years, 5);
    const postFiveYears = Math.max(0, years - 5);
    const firstFive = firstFiveYears * 21 * daily;
    const postFive = postFiveYears * 30 * daily;
    const twoYearCap = basic * 24;
    const raw = firstFive + postFive;
    return {
      daily: Math.round(daily * 100) / 100,
      firstFive: Math.round(firstFive * 100) / 100,
      postFive: Math.round(postFive * 100) / 100,
      total: Math.round(Math.min(raw, twoYearCap) * 100) / 100,
      capped: raw > twoYearCap,
    };
  }, [basicSalary, yearsService]);

  const handleCalculateServer = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setServerError("");
    try {
      const res = await api.estimateGratuityAndSalary({
        basic_salary_aed: Math.max(0, Number(basicSalary) || 0),
        years_of_service: Math.max(0, Number(yearsService) || 0),
        contract_type: contractType,
        target_role: targetRole.trim() || "Operations Specialist",
        target_country: targetCountry,
        experience_level: experienceLevel,
      });
      setServerResult(res);
    } catch (err) {
      setServerError(
        err instanceof Error
          ? err.message
          : "Could not fetch live salary benchmark right now. Local gratuity estimate remains active."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800/80 bg-slate-950/90 backdrop-blur-md sticky top-0 z-30">
        <div className="max-w-5xl mx-auto px-4 py-3.5 flex items-center justify-between">
          <Link href="/match" className="flex items-center gap-2.5">
            <Logo size="md" variant="light" />
          </Link>
          <div className="flex items-center gap-3 text-xs font-bold">
            <Link
              href="/ats-check"
              className="text-emerald-300 hover:text-emerald-200 transition-colors"
            >
              ATS CV Check
            </Link>
            <Link
              href="/match"
              className="text-slate-300 hover:text-white transition-colors"
            >
              60-Second Match
            </Link>
            <Link
              href={isAuthed ? "/dashboard" : "/login"}
              className="px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white transition-colors"
            >
              {isAuthed ? "Open Workspace" : "Start Free"}
            </Link>
          </div>
        </div>
      </header>

      <main className="max-w-5xl mx-auto px-4 py-10 space-y-8">
        <div className="text-center space-y-3 max-w-2xl mx-auto">
          <span className="inline-block text-[11px] font-bold px-3 py-1 rounded-full bg-emerald-950/80 border border-emerald-700/70 text-emerald-300">
            Free UAE &amp; GCC Career Calculators
          </span>
          <h1 className="text-3xl sm:text-4xl font-black tracking-tight text-white">
            UAE Labour Law Gratuity &amp; GCC Salary Negotiator
          </h1>
          <p className="text-xs sm:text-sm text-slate-400">
            Calculate your exact end-of-service benefit under UAE Federal Decree-Law No. 33 of 2021 and benchmark your next GCC offer package in AED.
          </p>
        </div>

        <form onSubmit={handleCalculateServer} className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Card 1: UAE Gratuity Calculator */}
          <section className="bg-slate-900 border border-slate-800 rounded-3xl p-6 space-y-5 shadow-xl">
            <div className="space-y-1">
              <h2 className="text-base font-extrabold text-white">
                UAE End-of-Service Gratuity Calculator
              </h2>
              <p className="text-xs text-slate-400">
                21 days basic wage/year (Years 1-5) and 30 days/year (Years 5+), capped at 2 years total basic salary.
              </p>
            </div>

            <div className="space-y-3 text-xs">
              <div>
                <label htmlFor="tools-basic-salary" className="block font-semibold text-slate-300 mb-1">
                  Monthly Basic Salary (AED) — excludes allowances
                </label>
                <input
                  id="tools-basic-salary"
                  name="basic_salary_aed"
                  type="number"
                  min={0}
                  step="100"
                  value={basicSalary}
                  onChange={(e) => {
                    setBasicSalary(e.target.value);
                    setServerResult((prev) =>
                      prev
                        ? {
                            ...prev,
                            total_gratuity_aed: undefined as any,
                            daily_basic_wage_aed: undefined as any,
                            first_five_years_aed: undefined as any,
                            post_five_years_aed: undefined as any,
                          }
                        : null
                    );
                  }}
                  className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-white outline-none focus:border-emerald-500"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label htmlFor="tools-years-service" className="block font-semibold text-slate-300 mb-1">
                    Years of Continuous Service
                  </label>
                  <input
                    id="tools-years-service"
                    name="years_of_service"
                    type="number"
                    min={0}
                    max={50}
                    step="0.1"
                    value={yearsService}
                    onChange={(e) => {
                      setYearsService(e.target.value);
                      setServerResult((prev) =>
                        prev
                          ? {
                              ...prev,
                              total_gratuity_aed: undefined as any,
                              daily_basic_wage_aed: undefined as any,
                              first_five_years_aed: undefined as any,
                              post_five_years_aed: undefined as any,
                            }
                          : null
                      );
                    }}
                    className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-white outline-none focus:border-emerald-500"
                  />
                </div>

                <div>
                  <label htmlFor="tools-contract-type" className="block font-semibold text-slate-300 mb-1">
                    Contract Termination Type
                  </label>
                  <select
                    id="tools-contract-type"
                    name="contract_type"
                    value={contractType}
                    onChange={(e) => {
                      setContractType(e.target.value);
                      setServerResult((prev) =>
                        prev
                          ? {
                              ...prev,
                              total_gratuity_aed: undefined as any,
                              daily_basic_wage_aed: undefined as any,
                              first_five_years_aed: undefined as any,
                              post_five_years_aed: undefined as any,
                            }
                          : null
                      );
                    }}
                    className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-white outline-none focus:border-emerald-500"
                  >
                    <option value="limited">Fixed-Term / Resignation</option>
                    <option value="termination">Employer Termination</option>
                    <option value="unlimited_resignation">Legacy Unlimited Transition</option>
                  </select>
                </div>
              </div>
            </div>

            <div className="bg-slate-950 border border-emerald-800/60 rounded-2xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-400">Estimated Total Gratuity</span>
                <span className="text-2xl font-black text-emerald-400">
                  AED {(serverResult?.total_gratuity_aed ?? instantEstimate.total).toLocaleString()}
                </span>
              </div>
              <div className="grid grid-cols-3 gap-2 text-[11px] text-slate-300 pt-2 border-t border-slate-800">
                <div>
                  <div className="text-slate-500">Daily Wage</div>
                  <div className="font-bold">AED {(serverResult?.daily_basic_wage_aed ?? instantEstimate.daily).toLocaleString()}</div>
                </div>
                <div>
                  <div className="text-slate-500">Years 1-5</div>
                  <div className="font-bold">AED {(serverResult?.first_five_years_aed ?? instantEstimate.firstFive).toLocaleString()}</div>
                </div>
                <div>
                  <div className="text-slate-500">Years 5+</div>
                  <div className="font-bold">AED {(serverResult?.post_five_years_aed ?? instantEstimate.postFive).toLocaleString()}</div>
                </div>
              </div>
              {Number(yearsService) < 1 && (
                <p className="text-[11px] text-amber-300">
                  Minimum 1 full year of continuous service is required to accrue UAE statutory gratuity.
                </p>
              )}
              {instantEstimate.capped && (
                <p className="text-[11px] text-blue-300">
                  Statutory cap applied: total gratuity cannot exceed 24 months of basic salary.
                </p>
              )}
            </div>
          </section>

          {/* Card 2: GCC Role Salary Benchmark & Negotiator */}
          <section className="bg-slate-900 border border-slate-800 rounded-3xl p-6 space-y-5 shadow-xl">
            <div className="space-y-1">
              <h2 className="text-base font-extrabold text-white">
                GCC Role Salary Benchmark &amp; Counter-Offer
              </h2>
              <p className="text-xs text-slate-400">
                Estimate monthly total packages in AED plus the optimal Basic vs. Allowance split to protect your future gratuity.
              </p>
            </div>

            <div className="space-y-3 text-xs">
              <div>
                <label htmlFor="tools-target-role" className="block font-semibold text-slate-300 mb-1">Target Role</label>
                <input
                  id="tools-target-role"
                  name="target_role"
                  type="text"
                  value={targetRole}
                  onChange={(e) => setTargetRole(e.target.value)}
                  list="uae-popular-roles"
                  placeholder="e.g. Senior Backend Engineer, Accountant, Nurse"
                  className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-white outline-none focus:border-blue-500"
                />
                <datalist id="uae-popular-roles">
                  {POPULAR_ROLES.map((r) => (
                    <option key={r} value={r} />
                  ))}
                </datalist>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label htmlFor="tools-target-country" className="block font-semibold text-slate-300 mb-1">GCC Market</label>
                  <select
                    id="tools-target-country"
                    name="target_country"
                    value={targetCountry}
                    onChange={(e) => setTargetCountry(e.target.value)}
                    className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-white outline-none focus:border-blue-500"
                  >
                    {GCC_COUNTRIES.map((c) => (
                      <option key={c.code} value={c.code}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label htmlFor="tools-experience-level" className="block font-semibold text-slate-300 mb-1">Seniority</label>
                  <select
                    id="tools-experience-level"
                    name="experience_level"
                    value={experienceLevel}
                    onChange={(e) => setExperienceLevel(e.target.value)}
                    className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-white outline-none focus:border-blue-500"
                  >
                    <option value="junior">Junior (0-2 yrs)</option>
                    <option value="mid">Mid-Level (2-5 yrs)</option>
                    <option value="senior">Senior / Manager (5+ yrs)</option>
                    <option value="executive">Director / Executive</option>
                  </select>
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 bg-blue-600 hover:bg-blue-500 disabled:opacity-60 text-white font-bold rounded-xl text-xs cursor-pointer transition-colors"
              >
                {loading ? "Calculating Benchmark & Script..." : "Calculate Salary Benchmark & Counter-Offer"}
              </button>
            </div>

            {serverError && (
              <div role="alert" className="rounded-2xl border border-rose-700/60 bg-rose-950/50 p-3 text-xs text-rose-200">
                {serverError}
              </div>
            )}

            {serverResult?.salary_benchmark ? (
              <div className="bg-slate-950 border border-blue-800/60 rounded-2xl p-4 space-y-2.5 text-xs">
                <div className="font-extrabold text-blue-300">
                  {serverResult.salary_benchmark.benchmark_range_aed}
                </div>
                <div className="text-[11px] text-slate-300">
                  <strong>Recommended Structure: </strong>
                  {serverResult.salary_benchmark.recommended_split}
                </div>
                <div className="bg-slate-900 border border-slate-800 rounded-xl p-3 text-[11px] text-slate-200 leading-relaxed">
                  <strong>Counter-Offer Script: </strong>
                  {serverResult.salary_benchmark.counter_offer_script}
                </div>
              </div>
            ) : (
              <div className="bg-slate-950 border border-slate-800 rounded-2xl p-4 text-[11px] text-slate-400">
                Click &ldquo;Calculate Salary Benchmark &amp; Counter-Offer&rdquo; to generate a role-specific AED allowance breakdown and negotiation script.
              </div>
            )}
          </section>
        </form>

        <section className="bg-gradient-to-r from-blue-950/70 to-emerald-950/70 border border-blue-800/50 rounded-3xl p-6 flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="space-y-1">
            <h3 className="text-sm font-extrabold text-white">
              Ready to land higher-paying GCC interviews?
            </h3>
            <p className="text-xs text-slate-300">
              Your first tailored white-label ATS CV, Cover Letter &amp; Salary Negotiation Prep Pack PDF is completely free.
            </p>
          </div>
          <Link
            href="/match"
            className="px-5 py-2.5 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-black rounded-xl text-xs shrink-0 transition-colors"
          >
            Check My CV Free
          </Link>
        </section>
      </main>
      <PublicFooter activePath="/tools" />
    </div>
  );
}
