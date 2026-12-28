import { cookies } from "next/headers";
import { Home } from "@/components/Home";
import { Landing } from "@/components/landing/Landing";

/** Signed in: your letters. Everybody else: what pwork is. The API still checks the cookie for every request. */
export default async function Page() {
  return (await cookies()).has("login") ? <Home /> : <Landing />;
}
