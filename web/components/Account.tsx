"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { getMe, signOut, type Me } from "@/lib/api";

/** Who is signed in, and the way in or out. */
export function Account({ signedIn }: { signedIn: boolean }) {
  const onLoginPage = usePathname() === "/login";
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (signedIn && !onLoginPage) getMe().then(setMe, () => {}); // the page itself shows the error
  }, [signedIn, onLoginPage]);

  async function leave() {
    try {
      await signOut();
      localStorage.removeItem("name");
      window.location.assign("/");
    } catch (problem) {
      setError((problem as Error).message); // never pretend that you are signed out
    }
  }

  if (onLoginPage) return null;
  if (!signedIn) return <Link href="/login" className="button quiet">Sign in</Link>;
  if (!me) return null;
  if (!me.email) return <Link href="/login?new" className="button keep">Create account</Link>; // a guest
  return (
    <>
      <span className="who" title={me.email}>{error || me.email}</span>
      <button className="quiet" onClick={leave}>Sign out</button>
    </>
  );
}
