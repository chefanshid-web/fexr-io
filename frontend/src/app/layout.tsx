import "./globals.css";
import Script from "next/script";
import { Instrument_Serif, JetBrains_Mono, Plus_Jakarta_Sans } from "next/font/google";
import GoogleAuthProvider from "@/components/GoogleAuthProvider";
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
  title: "FLEXIR.AI — GCC Career Intelligence & Direct Outreach Workbench",
  description:
    "Candidate-controlled ATS alignment, hiring manager identification, and structured interview preparation for the UAE and GCC.",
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
        <GoogleAuthProvider>
          <MotionSystemProvider>
            <PageViewTracker />
            {children}
            <GlobalUXWidgets />
          </MotionSystemProvider>
        </GoogleAuthProvider>
      </body>
    </html>
  );
}
