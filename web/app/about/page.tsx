import { cookies } from "next/headers";
import { Landing } from "@/components/landing/Landing";

/** The landing page again, also for people who are signed in. */
export default async function Page() {
  return <Landing signedIn={(await cookies()).has("login")} />;
}
