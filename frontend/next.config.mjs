import path from "path";
import { fileURLToPath } from "url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  eslint: {
    ignoreDuringBuilds: true,
  },
  images: {
    unoptimized: true,
  },
  async redirects() {
    if (process.env.REDIRECT_VERCEL_TO_CF === "true") {
      const targetBase = (
        process.env.NEXT_PUBLIC_CF_PAGES_URL || "https://flexir-ai.pages.dev"
      ).replace(/\/+$/, "");
      return [
        {
          source: "/:path*",
          has: [
            {
              type: "host",
              value: "frontend-opal-tau-20.vercel.app",
            },
          ],
          destination: `${targetBase}/:path*`,
          permanent: true,
        },
        {
          source: "/:path*",
          has: [
            {
              type: "host",
              value: "frontend-ansgid.vercel.app",
            },
          ],
          destination: `${targetBase}/:path*`,
          permanent: true,
        },
      ];
    }
    return [];
  },
  webpack: (config) => {
    config.resolve.alias = {
      ...(config.resolve.alias || {}),
      "@": path.resolve(__dirname, "src"),
    };
    return config;
  },
};

export default nextConfig;
