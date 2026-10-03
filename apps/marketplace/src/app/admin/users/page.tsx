import type { Metadata } from "next";
import { Users } from "lucide-react";
import { prisma } from "@/lib/db";
import { requireAdmin } from "@/lib/auth";
import { formatDate } from "@/lib/utils";
import { setUserRoleAction } from "../actions";

export const metadata: Metadata = { title: "Users" };

const ROLE_CLASSES: Record<string, string> = {
  ADMIN: "bg-brand-50 text-brand-700 border-brand-200 dark:bg-brand-500/15 dark:text-brand-300 dark:border-brand-500/40",
  SELLER: "bg-brand-50 text-brand-700 border-brand-200 dark:bg-brand-500/15 dark:text-brand-300 dark:border-brand-500/40",
  BUYER: "bg-ink-50 dark:bg-ink-800 text-ink-600 dark:text-ink-300 border-ink-200 dark:border-ink-700",
};

export default async function AdminUsersPage(props: PageProps<"/admin/users">) {
  const searchParams = await props.searchParams;
  const admin = await requireAdmin();

  const users = await prisma.user.findMany({
    orderBy: { createdAt: "desc" },
    include: {
      _count: { select: { agents: true, purchases: true, reviews: true } },
    },
  });

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">Users</h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        Roles control what a user can do — sellers list agents, admins moderate the platform.
      </p>

      {searchParams.updated === "1" && (
        <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          Role updated.
        </div>
      )}

      <div className="mt-6 overflow-x-auto rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900">
        <table className="w-full min-w-[720px] text-left text-sm">
          <thead className="border-b border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 text-xs uppercase tracking-wider text-ink-400">
            <tr>
              <th className="px-4 py-3 font-medium">User</th>
              <th className="px-4 py-3 font-medium">Role</th>
              <th className="px-4 py-3 font-medium">Agents</th>
              <th className="px-4 py-3 font-medium">Purchases</th>
              <th className="px-4 py-3 font-medium">Joined</th>
              <th className="px-4 py-3 font-medium">Change role</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-ink-100">
            {users.map((user) => {
              const isSelf = user.id === admin.sub;
              return (
                <tr key={user.id} className="hover:bg-ink-50 dark:hover:bg-ink-800/60">
                  <td className="px-4 py-3">
                    <p className="font-medium text-ink-900 dark:text-ink-100">{user.name}</p>
                    <p className="text-xs text-ink-400">{user.email}</p>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={
                        "rounded-full border px-2 py-0.5 text-[11px] font-medium " +
                        ROLE_CLASSES[user.role]
                      }
                    >
                      {user.role}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-ink-600 dark:text-ink-300">{user._count.agents}</td>
                  <td className="px-4 py-3 text-ink-600 dark:text-ink-300">{user._count.purchases}</td>
                  <td className="px-4 py-3 text-ink-500 dark:text-ink-400">{formatDate(user.createdAt)}</td>
                  <td className="px-4 py-3">
                    {isSelf ? (
                      <span className="text-xs text-ink-400">That&apos;s you</span>
                    ) : (
                      <form action={setUserRoleAction} className="flex items-center gap-2">
                        <input type="hidden" name="userId" value={user.id} />
                        <select
                          name="role"
                          defaultValue={user.role}
                          className="rounded-lg border border-ink-300 dark:border-ink-600 px-2 py-1.5 text-xs text-ink-800 dark:text-ink-200 focus:border-brand-500 focus:outline-none"
                        >
                          <option value="BUYER">BUYER</option>
                          <option value="SELLER">SELLER</option>
                          <option value="ADMIN">ADMIN</option>
                        </select>
                        <button
                          type="submit"
                          className="rounded-lg border border-ink-300 dark:border-ink-600 px-2.5 py-1.5 text-xs font-semibold text-ink-600 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
                        >
                          Save
                        </button>
                      </form>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <p className="mt-4 flex items-center gap-2 text-xs text-ink-400">
        <Users className="h-3.5 w-3.5" /> {users.length} registered users
      </p>
    </div>
  );
}
