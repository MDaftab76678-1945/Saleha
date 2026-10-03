import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { AgentForm } from "../AgentForm";
import { requireUser } from "@/lib/auth";
import { prisma } from "@/lib/db";

export const metadata: Metadata = { title: "New agent" };

export default async function NewAgentPage() {
  const user = await requireUser("/dashboard/agents/new");
  if (!user) redirect("/login");

  const categories = await prisma.category.findMany({ orderBy: { name: "asc" }, select: { id: true, name: true } });

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">Publish a new agent</h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        Start from a manifest (recommended) or fill the form manually. Nothing goes public until
        you submit and an admin approves it.
      </p>
      <div className="mt-6">
        <AgentForm categories={categories} />
      </div>
    </div>
  );
}
