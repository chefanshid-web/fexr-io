// frontend/src/lib/redditPixel.ts
//
// Reddit Ads pixel helpers. Every call is a no-op during server rendering and
// when the pixel script is blocked (ad blockers), so product flows can call
// them unconditionally.

export const REDDIT_PIXEL_ID = "a2_k6dzefts55f5";

const SIGNUP_STORAGE_KEY = "flexir_reddit_signup_tracked";

declare global {
  interface Window {
    rdt?: (...args: unknown[]) => void;
  }
}

/** True once a SignUp conversion has fired in this page session. */
let signupTrackedThisSession = false;

/** Tracks a Reddit conversion event if the pixel has loaded. */
export function trackRedditEvent(
  event: string,
  payload?: Record<string, unknown>
): void {
  if (typeof window === "undefined") return;
  const rdt = window.rdt;
  if (typeof rdt !== "function") return;

  try {
    if (payload && Object.keys(payload).length > 0) {
      rdt("track", event, payload);
    } else {
      rdt("track", event);
    }
  } catch {
    // Analytics must never break a user flow.
  }
}

const readTrackedSignups = (): string[] => {
  try {
    const raw = window.localStorage.getItem(SIGNUP_STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed)
      ? parsed.filter((value): value is string => typeof value === "string")
      : [];
  } catch {
    return [];
  }
};

/**
 * Fires the SignUp + Lead conversions once per account.
 *
 * `identity` is usually the account email. When omitted (for example, a Google
 * OAuth user arriving from onboarding), any previous sign-up record on this
 * browser suppresses the event so refreshing a page can never double count.
 */
export function trackSignUpOnce(identity?: string | null): boolean {
  if (typeof window === "undefined") return false;
  if (signupTrackedThisSession) return false;

  const id = (identity || "").trim().toLowerCase();
  const tracked = readTrackedSignups();
  if (id ? tracked.includes(id) : tracked.length > 0) return false;

  signupTrackedThisSession = true;
  trackRedditEvent("SignUp");
  trackRedditEvent("Lead");

  try {
    window.localStorage.setItem(
      SIGNUP_STORAGE_KEY,
      JSON.stringify(id ? [...tracked, id] : [...tracked, "unknown"])
    );
  } catch {
    // Storage can be unavailable (private mode, locked-down browsers). The
    // in-session flag still prevents a duplicate fire on the same page.
  }

  return true;
}
