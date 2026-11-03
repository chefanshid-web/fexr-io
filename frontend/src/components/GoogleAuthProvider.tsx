"use client";

import React from "react";
import { GoogleOAuthProvider } from "@react-oauth/google";

const RAW_GOOGLE_CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID || "";
export const isGoogleConfigured = Boolean(
  RAW_GOOGLE_CLIENT_ID && !RAW_GOOGLE_CLIENT_ID.startsWith("YOUR_GOOGLE")
);
export const GOOGLE_CLIENT_ID = isGoogleConfigured
  ? RAW_GOOGLE_CLIENT_ID
  : "dev-placeholder-client-id.apps.googleusercontent.com";

export default function GoogleAuthProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <GoogleOAuthProvider clientId={GOOGLE_CLIENT_ID}>
      {children}
    </GoogleOAuthProvider>
  );
}
