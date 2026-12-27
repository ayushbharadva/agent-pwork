"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { getMe, signOut } from "@/lib/api";

/** Who is signed in, and the way out. */
export function Account() {
  const onLoginPage = usePathname() === "/login";
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!onLoginPage) getMe().then((me) => setEmail(me.email), () => {}); // the page itself shows the error
  }, [onLoginPage]);

  async function leave() {
    try {
      await signOut();
      localStorage.removeItem("name");
      window.location.assign("/login");
    } catch (problem) {
      setError((problem as Error).message); // never pretend that you are signed out
    }
  }

  if (onLoginPage || !email) return null;
  return (
    <>
      <span className="who" title={email}>{error || email}</span>
      <button className="quiet" onClick={leave}>Sign out</button>
    </>
  );
}
