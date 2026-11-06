"use client";

import React from "react";
import { GoogleOAuthProvider } from "@react-oauth/google";

const rawClientId = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID || "";
const cleanEnvId = rawClientId.replace(/^\uFEFF/, "").trim();

const GOOGLE_CLIENT_ID =
  cleanEnvId ||
  "153475735203-kl0l0akj5c6t8hadq3ic17ic54kk7enc.apps.googleusercontent.com";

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
