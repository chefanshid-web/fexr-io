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
  title: "FLEXIR.AI — Free CV Match & ATS Checker for GCC Jobs",
  description:
    "Match your CV with jobs across the UAE and GCC. Get a tailored CV, cover letter and interview preparation. Your first application pack is free, then 10 AED each.",
  openGraph: {
    type: "website",
    url: "https://flexir-ai.pages.dev",
    title: "FLEXIR.AI — Free CV Match & ATS Checker for GCC Jobs",
    description:
      "Match your CV with jobs across the UAE and GCC. Get a tailored CV, cover letter and interview preparation. Your first application pack is free, then 10 AED each.",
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
      "@id": "https://flexir-ai.pages.dev/#organization",
      name: "FLEXIR.AI",
      url: "https://flexir-ai.pages.dev",
      logo: "https://flexir-ai.pages.dev/icon.png",
      email: "flexirjobsuae@gmail.com",
      sameAs: [
        "https://github.com/chefanshid-web/fexr-io",
      ],
      description:
        "Match your CV with jobs across the UAE and GCC. Get a tailored CV, cover letter and interview preparation. Your first application pack is free, then 10 AED each.",
      foundingLocation: {
        "@type": "Place",
        name: "United Arab Emirates",
      },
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
        email: "flexirjobsuae@gmail.com",
        availableLanguage: ["English", "Arabic"],
      },
    },
    {
      "@type": "SoftwareApplication",
      "@id": "https://flexir-ai.pages.dev/#software",
      name: "FLEXIR.AI",
      applicationCategory: "BusinessApplication",
      operatingSystem: "Web",
      url: "https://flexir-ai.pages.dev",
      publisher: {
        "@id": "https://flexir-ai.pages.dev/#organization",
      },
      description:
        "Match your CV with jobs across the UAE and GCC. Get a tailored CV, cover letter and interview preparation. Your first application pack is free, then 10 AED each.",
      featureList: [
        "ATS CV check and candidate review",
        "Watermark-free, single-column PDF and DOCX exports",
        "Cover letters and interview preparation",
        "Optional Line Manager outreach where available",
      ],
      offers: [
        {
          "@type": "Offer",
          name: "ATS Check & First Application Pack (Free)",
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
          name: "Application Unlock + UAE Line Manager Add-On",
          price: "20",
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
