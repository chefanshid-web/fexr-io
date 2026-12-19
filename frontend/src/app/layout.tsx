import "./globals.css";
import Script from "next/script";
import { Instrument_Serif, JetBrains_Mono, Plus_Jakarta_Sans } from "next/font/google";
import GlobalUXWidgets from "@/components/GlobalUXWidgets";
import PageViewTracker from "@/components/PageViewTracker";
import { MotionSystemProvider } from "@/components/motion/MotionSystem";
import { REDDIT_PIXEL_ID } from "@/lib/redditPixel";

const plusJakartaSans = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700", "800"],
  variable: "--font-sans",
  display: "swap",
});

const instrumentSerif = Instrument_Serif({
  subsets: ["latin"],
  weight: ["400"],
  style: ["normal", "italic"],
  variable: "--font-display",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata = {
  metadataBase: new URL("https://flexir-ai.pages.dev"),
  title: "FLEXIR.AI — GCC Career Intelligence & Direct Outreach Workbench",
  description:
    "Candidate-controlled ATS alignment, hiring manager identification, and structured interview preparation for the UAE and GCC.",
  openGraph: {
    type: "website",
    url: "https://flexir-ai.pages.dev",
    title: "FLEXIR.AI — GCC Career Intelligence & Direct Outreach Workbench",
    description:
      "Candidate-controlled ATS alignment, hiring manager identification, and structured interview preparation for the UAE and GCC.",
    siteName: "FLEXIR.AI",
  },
  manifest: "/manifest.json",
  icons: {
    icon: [
      { url: "/icon.svg", type: "image/svg+xml" },
      { url: "/icon.png", type: "image/png" },
    ],
    shortcut: "/favicon.ico",
    apple: "/icon.png",
  },
};

const structuredData = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "Organization",
      name: "FLEXIR.AI",
      url: "https://flexir-ai.pages.dev",
      logo: "https://flexir-ai.pages.dev/icon.png",
      description:
        "UAE and GCC AI Career Co-Pilot built by a UAE-based solo builder, providing candidate-controlled ATS CV alignment, white-label exports, hiring manager discovery, and interview preparation.",
      areaServed: [
        "United Arab Emirates",
        "Saudi Arabia",
        "Qatar",
        "Kuwait",
        "Bahrain",
        "Oman",
      ],
      contactPoint: {
        "@type": "ContactPoint",
        contactType: "customer support",
        email: "chefanshid@gmail.com",
        availableLanguage: ["English", "Arabic"],
      },
    },
    {
      "@type": "SoftwareApplication",
      name: "FLEXIR.AI",
      applicationCategory: "BusinessApplication",
      operatingSystem: "Web",
      url: "https://flexir-ai.pages.dev",
      description:
        "Candidate-controlled ATS CV alignment, white-label exports, hiring manager discovery, and structured interview preparation for the UAE and GCC; secured by HTTPS/TLS, Google OAuth, and Dodo Payments, Paddle, Stripe, and Tap Payments checkout.",
      offers: [
        {
          "@type": "Offer",
          name: "First Application Pack (Free)",
          price: "0",
          priceCurrency: "AED",
        },
        {
          "@type": "Offer",
          name: "Single Application Unlock",
          price: "10",
          priceCurrency: "AED",
        },
        {
          "@type": "Offer",
          name: "Application Unlock + Line Manager Add-On",
          price: "20",
          priceCurrency: "AED",
        },
        {
          "@type": "Offer",
          name: "Pro Unlimited Monthly",
          price: "99",
          priceCurrency: "AED",
        },
      ],
    },
  ],
};

export const viewport = {
  width: "device-width",
  initialScale: 1,
  maximumScale: 5,
  themeColor: "#0c1118",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="en"
      className={`${plusJakartaSans.variable} ${instrumentSerif.variable} ${jetbrainsMono.variable} overflow-x-clip max-w-full`}
    >
      <body className="min-h-screen bg-[var(--surface-base)] text-[var(--ink-primary)] antialiased font-sans overflow-x-clip max-w-full">
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(structuredData) }}
        />
        <Script
          id="reddit-pixel"
          strategy="afterInteractive"
          dangerouslySetInnerHTML={{
            __html: `
              !function(w,d){
                if(!w.rdt){
                  var p=w.rdt=function(){p.sendEvent?p.sendEvent.apply(p,arguments):p.callQueue.push(arguments)};
                  p.callQueue=[];
                  var t=d.createElement("script");
                  t.src="https://www.redditstatic.com/ads/pixel.js";
                  t.async=!0;
                  var s=d.getElementsByTagName("script")[0];
                  s.parentNode.insertBefore(t,s);
                }
              }(window,document);
              rdt('init','${REDDIT_PIXEL_ID}');
              rdt('track','PageVisit');
            `,
          }}
        />
        <MotionSystemProvider>
          <PageViewTracker />
          {children}
          <GlobalUXWidgets />
        </MotionSystemProvider>
      </body>
    </html>
  );
}
