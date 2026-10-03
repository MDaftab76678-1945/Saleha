import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { AuthForm } from "../AuthForm";
import { getSession } from "@/lib/auth";

export const metadata: Metadata = { title: "Sign in" };

export default async function LoginPage(props: PageProps<"/login">) {
  const searchParams = await props.searchParams;
  if (await getSession()) redirect("/dashboard");

  const next = typeof searchParams.next === "string" ? searchParams.next : undefined;
  const resetDone = searchParams.reset === "1";

  return (
    <>
      <h2 className="sr-only">Sign in</h2>
      <AuthForm mode="login" next={next} resetDone={resetDone} />
    </>
  );
}
