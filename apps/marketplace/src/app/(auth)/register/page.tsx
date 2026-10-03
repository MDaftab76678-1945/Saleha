import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { AuthForm } from "../AuthForm";
import { getSession } from "@/lib/auth";

export const metadata: Metadata = { title: "Create account" };

export default async function RegisterPage(props: PageProps<"/register">) {
  const searchParams = await props.searchParams;
  if (await getSession()) redirect("/dashboard");

  const next = typeof searchParams.next === "string" ? searchParams.next : undefined;

  return (
    <>
      <h2 className="sr-only">Create account</h2>
      <AuthForm mode="register" next={next} />
    </>
  );
}
