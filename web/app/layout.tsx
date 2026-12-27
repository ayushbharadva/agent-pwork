import type { Metadata } from "next";
import { Courier_Prime, Libre_Franklin } from "next/font/google";
import Link from "next/link";
import type { ReactNode } from "react";
import { Account } from "@/components/Account";
import "./globals.css";

const sans = Libre_Franklin({ subsets: ["latin"], variable: "--sans" });
const letter = Courier_Prime({ subsets: ["latin"], weight: ["400", "700"], variable: "--letter" });

export const metadata: Metadata = { title: "AI Paperwork Agent" };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${letter.variable}`}>
      <body>
        <nav>
          <Link href="/">AI Paperwork Agent</Link>
          <Account />
        </nav>
        {children}
      </body>
    </html>
  );
}
