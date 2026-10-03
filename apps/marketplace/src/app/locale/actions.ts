"use server";

import { cookies } from "next/headers";
import { revalidatePath } from "next/cache";
import { LOCALE_COOKIE, isLocale } from "@/lib/i18n";

export async function setLocaleAction(formData: FormData): Promise<void> {
  const next = String(formData.get("locale") ?? "");
  if (isLocale(next)) {
    const store = await cookies();
    store.set(LOCALE_COOKIE, next, {
      maxAge: 60 * 60 * 24 * 365,
      path: "/",
      sameSite: "lax",
    });
  }
  revalidatePath("/", "layout");
}
