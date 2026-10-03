import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { completePurchaseBySession } from "@/lib/purchases";

export const metadata: Metadata = { title: "Payment complete" };

export default async function CheckoutSuccessPage(props: PageProps<"/checkout/success">) {
  const searchParams = await props.searchParams;
  const sessionId = typeof searchParams.session_id === "string" ? searchParams.session_id : "";

  if (sessionId) {
    await completePurchaseBySession(sessionId);
  }

  redirect("/dashboard/purchases?paid=1");
}
