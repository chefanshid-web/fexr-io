import "./globals.css";
import GoogleAuthProvider from "@/components/GoogleAuthProvider";

export const metadata = {
  title: "Fexr.io - AI Career Co-Pilot for GCC Candidates",
  description: "ATS optimization, hiring manager intelligence, and tough interview simulation for the GCC market.",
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

