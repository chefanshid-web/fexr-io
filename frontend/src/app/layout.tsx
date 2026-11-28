import "./globals.css";
import GoogleAuthProvider from "@/components/GoogleAuthProvider";

export const metadata = {
  title: "FLEXIR.AI - AI Career Co-Pilot for GCC Candidates",
  description: "ATS optimization, hiring manager intelligence, and tough interview simulation for the GCC market.",
  icons: {
    icon: [
      { url: "/icon.svg", type: "image/svg+xml" },
      { url: "/icon.png", type: "image/png" },
    ],
    shortcut: "/favicon.ico",
    apple: "/icon.png",
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="bg-gray-50 min-h-screen text-gray-900 antialiased font-sans">
        <GoogleAuthProvider>{children}</GoogleAuthProvider>
      </body>
    </html>
  );
}

