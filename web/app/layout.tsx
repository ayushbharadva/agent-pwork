import type { Metadata, Viewport } from "next";
import { cookies } from "next/headers";
import { Geist, Literata } from "next/font/google";
import Link from "next/link";
import type { ReactNode } from "react";
import { Account } from "@/components/Account";
import { SavedTheme } from "@/components/SavedTheme";
import { ThemeSwitch } from "@/components/ThemeSwitch";
import "./globals.css";

// latin-ext has the ₹ sign.
const sans = Geist({ subsets: ["latin", "latin-ext"], variable: "--font-sans" });
const letter = Literata({ subsets: ["latin", "latin-ext"], variable: "--font-letter" }); // only for real letters

const title = "pwork: your paperwork, done";
const description = "See what changed before you renew. pwork compares your insurance renewal with last year's policy, explains it in 10 Indian languages, and writes the email.";
export const metadata: Metadata = {
  metadataBase: new URL("https://pwork.site"),
  title,
  description,
  openGraph: { title, description, url: "/", siteName: "pwork" },
  twitter: { card: "summary_large_image" },
};
export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f1f6f6" },
    { media: "(prefers-color-scheme: dark)", color: "#0b1315" },
  ],
};

export default async function Layout({ children }: { children: ReactNode }) {
  const signedIn = (await cookies()).has("login");
  return (
    // suppressHydrationWarning: SavedTheme may add data-theme before React starts
    <html lang="en" className={`${sans.variable} ${letter.variable}`} suppressHydrationWarning>
      <head>
        <SavedTheme />
      </head>
      <body>
        <header className="bar">
          <div className="in">
            <Link href="/" className="brand">
              <svg viewBox="0 0 28 28" aria-hidden="true">
                <rect x="3" y="5" width="15" height="19" rx="3" className="old" />
                <rect x="10" y="3" width="15" height="19" rx="3" />
                <path d="M14 9h7M14 13h7M14 17h4" />
              </svg>
              pwork
            </Link>
            <span className="tools">
              <ThemeSwitch />
              <Account signedIn={signedIn} />
            </span>
          </div>
        </header>
        {children}
      </body>
    </html>
  );
}
