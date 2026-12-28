import { LoginForm } from "@/components/LoginForm";

/** /login?new opens the form for a new account. */
export default async function Page({ searchParams }: { searchParams: Promise<{ new?: string }> }) {
  return <LoginForm startNew={(await searchParams).new !== undefined} />;
}
