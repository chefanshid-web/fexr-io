import "./globals.css";
import GoogleAuthProvider from "@/components/GoogleAuthProvider";
import GlobalUXWidgets from "@/components/GlobalUXWidgets";

export const metadata = {
  title: "FLEXIR.AI - AI Career Co-Pilot for GCC Candidates",
  description: "ATS optimization, hiring manager intelligence, and tough interview simulation for the GCC market.",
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
  themeColor: "#0B1120",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="overflow-x-hidden max-w-full">
      <body className="bg-gray-50 min-h-screen text-gray-900 antialiased font-sans overflow-x-hidden max-w-full">
        <GoogleAuthProvider>
          {children}
          <GlobalUXWidgets />
        </GoogleAuthProvider>
      </body>
    </html>
  );
}

