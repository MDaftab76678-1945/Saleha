"use server";

import { prisma } from "@/lib/db";
import { getLocale } from "@/lib/i18n";

export type NewsletterState = { ok: boolean; message: string };

export async function subscribeNewsletterAction(
  _prev: NewsletterState,
  formData: FormData
): Promise<NewsletterState> {
  const locale = await getLocale();
  const email = String(formData.get("email") ?? "").trim().toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email) || email.length > 254) {
    return {
      ok: false,
      message: locale === "ur" ? "درست ای میل ایڈرس درج کریں۔" : "Enter a valid email address.",
    };
  }

  try {
    await prisma.newsletterSubscriber.upsert({
      where: { email },
      update: {},
      create: { email },
    });
  } catch {
    return {
      ok: false,
      message:
        locale === "ur"
          ? "ابھی سبسکرائب نہیں ہو سکا — بعد میں کوشش کریں۔"
          : "Could not subscribe right now — try again later.",
    };
  }

  return {
    ok: true,
    message:
      locale === "ur"
        ? "سبسکرائب ہو گیا — ہفتہ وار خلاصہ آ رہا ہے۔"
        : "Subscribed — weekly marketplace digest incoming.",
  };
}
