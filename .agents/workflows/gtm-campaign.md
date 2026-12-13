---
description: Slash command workflow to execute the FLEXIR.AI Auto-GTM campaign generator and produce ready-to-launch GCC advertising and outreach packs.
---

# /gtm-campaign Workflow

## Purpose
The `/gtm-campaign` workflow automates the end-to-end generation of ready-to-deploy multi-channel advertising and outreach campaigns for **FLEXIR.AI**. It invokes the `flexir-gtm-advertiser` skill to generate structured ad creatives, video scripts, community value posts, and B2B2C creator outreach sequences tailored to UAE and GCC job markets.

---

## Execution Protocol

### Step 1: Input Resolution & Scope Lock
Determine campaign parameters (or apply defaults):
- **Target Geography:** Default to UAE (Dubai, Abu Dhabi, Sharjah). Optional extensions: KSA (Riyadh, Jeddah), Qatar (Doha).
- **Core Personas:**
  1. Visit-Visa Job Seekers (urgency, no wasta).
  2. Career Pivoters (hospitality/retail to corporate).
  3. Active LinkedIn/Indeed Applicants (bypassing portal black holes).
  4. UAE Career Creators & WhatsApp Group Admins.
- **Language Scope:** Bilingual English & Arabic (MSA for search/formal, Gulf Arabic for social/video).
- **Pricing & Invariants Check:**
  - 1st Full Application: FREE (0 AED).
  - Pay-as-you-go unlocks: 10 AED (+ 1.50 AED fee).
  - Line Manager Finder: +10 AED.
  - White-label: 100% watermark-free.
  - Format: 90%+ ATS CV + STAR Cover Letter with candidate photo.

---

### Step 2: Channel Creative Generation
Generate the full creative package covering all major performance and organic acquisition channels:

1. **Meta (Facebook & Instagram Feed + Reels Ads):**
   - 4 persona-specific English variants.
   - 4 persona-specific Arabic variants (conversational Gulf dialect).
   - Headline, Primary Text, Creative Angle, and CTA Button.
2. **TikTok Ads & Organic Spark Posts:**
   - 3 high-hook video ad concepts.
   - Hook in first 3 seconds, UI screen-demo in middle, risk-reversal CTA.
3. **Google Search Intent Ads:**
   - Responsive Search Ads with 15 headlines (<= 30 characters) and 4 descriptions (<= 90 characters).
   - Negative keyword list to prevent wasted ad spend (e.g., "free resume templates word", "canva cv").
4. **Short-Form Video Scripts (TikTok, IG Reels, YouTube Shorts):**
   - Second-by-second storyboard scripts (30s and 60s) with explicit visual action, captions, and voiceover.
5. **Community Value Posts (WhatsApp & Facebook UAE Job Groups):**
   - 3 value-first, anti-spam posts providing actionable ATS tips and a direct free trial link.
6. **B2B2C Influencer & Admin Outreach Sequence:**
   - Day 1: Personalized cold message offering free tester code.
   - Day 3: Social proof follow-up.
   - Day 7: Exclusive Creator Cohort Code granting 2 free unlocks.

---

### Step 3: Attribution Link Synthesis
Ensure every destination link follows the strict UTM parameter structure:
- Base: `https://flexir-ai.pages.dev/match`
- Parameters: `utm_source`, `utm_medium`, `utm_campaign`, `utm_content`, and optional `ref`.

---

### Step 4: Asset Generation & Output Persistence
Save generated campaigns to `marketing/<CAMPAIGN_NAME>.md` (default: `marketing/FLEXIR_LAUNCH_CAMPAIGN_PACK.md`).
Verify that all character limits, dialect rules, and zero-emoji guidelines are strictly enforced.
