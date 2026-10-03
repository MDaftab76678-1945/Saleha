"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";
import { prisma } from "@/lib/db";
import {
  createSession,
  destroySession,
  hashPassword,
  requireUser,
  verifyPassword,
} from "@/lib/auth";

const handle = z
  .string()
  .trim()
  .max(40)
  .regex(/^[A-Za-z0-9_]*$/, "Handle may contain letters, numbers and underscores");

const profileSchema = z.object({
  name: z.string().trim().min(2, "Name must be at least 2 characters").max(60),
  bio: z.string().trim().max(500),
  website: z.string().trim().max(200),
  image: z.string().trim().max(300),
  twitter: handle,
  github: handle,
});

function fail(code: string): never {
  redirect(`/dashboard/settings?error=${code}`);
}

async function reissueSession(userId: string): Promise<void> {
  const user = await prisma.user.findUnique({ where: { id: userId } });
  if (!user) return;
  await createSession({
    sub: user.id,
    role: user.role,
    name: user.name,
    email: user.email,
    v: user.sessionVersion,
    img: user.image,
  });
}

export async function saveProfileAction(formData: FormData): Promise<void> {
  const session = await requireUser("/dashboard/settings");

  const websiteRaw = String(formData.get("website") ?? "").trim();
  const website = websiteRaw
    ? websiteRaw.startsWith("http://") || websiteRaw.startsWith("https://")
      ? websiteRaw
      : `https://${websiteRaw}`
    : "";

  const imageRaw = String(formData.get("image") ?? "").trim();
  if (imageRaw && !/^https?:\/\//i.test(imageRaw)) fail("profile");

  const parsed = profileSchema.safeParse({
    name: formData.get("name"),
    bio: String(formData.get("bio") ?? "").trim(),
    website,
    image: imageRaw,
    twitter: String(formData.get("twitter") ?? "").trim().replace(/^@/, ""),
    github: String(formData.get("github") ?? "").trim().replace(/^@/, ""),
  });
  if (!parsed.success) fail("profile");

  const { name, bio, image, twitter, github } = parsed.data;
  await prisma.user.update({
    where: { id: session.sub },
    data: {
      name,
      bio: bio || null,
      website: parsed.data.website || null,
      image: image || null,
      twitter: twitter || null,
      github: github || null,
    },
  });

  await reissueSession(session.sub);

  revalidatePath("/dashboard/settings");
  revalidatePath("/dashboard");
  redirect("/dashboard/settings?saved=1");
}

const passwordSchema = z.object({
  current: z.string().min(1, "Current password is required"),
  next: z.string().min(8, "Password must be at least 8 characters").max(100),
  confirm: z.string(),
});

export async function changePasswordAction(formData: FormData): Promise<void> {
  const session = await requireUser("/dashboard/settings");

  const parsed = passwordSchema.safeParse({
    current: formData.get("current"),
    next: formData.get("next"),
    confirm: formData.get("confirm"),
  });
  if (!parsed.success) fail("password-short");
  if (parsed.data.next !== parsed.data.confirm) fail("password-match");

  const user = await prisma.user.findUnique({ where: { id: session.sub } });
  if (!user || !(await verifyPassword(parsed.data.current, user.passwordHash))) {
    fail("bad-password");
  }

  const updated = await prisma.user.update({
    where: { id: user.id },
    data: {
      passwordHash: await hashPassword(parsed.data.next),
      sessionVersion: { increment: 1 },
    },
  });

  await createSession({
    sub: updated.id,
    role: updated.role,
    name: updated.name,
    email: updated.email,
    v: updated.sessionVersion,
    img: updated.image,
  });

  revalidatePath("/dashboard/settings");
  redirect("/dashboard/settings?security=1");
}

const emailSchema = z.string().trim().toLowerCase().email("Enter a valid email");

export async function changeEmailAction(formData: FormData): Promise<void> {
  const session = await requireUser("/dashboard/settings");

  const parsedEmail = emailSchema.safeParse(formData.get("next-email"));
  if (!parsedEmail.success) fail("email-format");

  const currentPassword = String(formData.get("current-password") ?? "");
  const user = await prisma.user.findUnique({ where: { id: session.sub } });
  if (!user || !(await verifyPassword(currentPassword, user.passwordHash))) {
    fail("bad-password");
  }

  const taken = await prisma.user.findUnique({ where: { email: parsedEmail.data } });
  if (taken && taken.id !== user.id) fail("email-taken");

  await prisma.user.update({ where: { id: user.id }, data: { email: parsedEmail.data } });
  await reissueSession(user.id);

  revalidatePath("/dashboard/settings");
  redirect("/dashboard/settings?account=1");
}

export async function signOutOtherDevicesAction(): Promise<void> {
  const session = await requireUser("/dashboard/settings");

  const updated = await prisma.user.update({
    where: { id: session.sub },
    data: { sessionVersion: { increment: 1 } },
  });

  await createSession({
    sub: updated.id,
    role: updated.role,
    name: updated.name,
    email: updated.email,
    v: updated.sessionVersion,
    img: updated.image,
  });

  revalidatePath("/dashboard/settings");
  redirect("/dashboard/settings?sessions=1");
}

export async function deleteAccountAction(formData: FormData): Promise<void> {
  const session = await requireUser("/dashboard/settings");

  const confirmEmail = String(formData.get("confirm-email") ?? "").trim().toLowerCase();
  const password = String(formData.get("password") ?? "");

  if (confirmEmail !== session.email.toLowerCase()) fail("confirm-match");

  const user = await prisma.user.findUnique({
    where: { id: session.sub },
    select: { passwordHash: true, role: true },
  });
  if (!user || !(await verifyPassword(password, user.passwordHash))) fail("bad-password");

  const listings = await prisma.agent.count({ where: { sellerId: session.sub } });
  if (listings > 0) fail("has-listings");

  if (user.role === "ADMIN") {
    const otherAdmins = await prisma.user.count({
      where: { role: "ADMIN", id: { not: session.sub } },
    });
    if (otherAdmins === 0) fail("last-admin");
  }

  await prisma.user.delete({ where: { id: session.sub } });
  await destroySession();
  redirect("/");
}
