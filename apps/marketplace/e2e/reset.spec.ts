import { test, expect, type Page } from "@playwright/test";

async function register(page: Page, email: string) {
  await page.goto("/register");
  await page.getByLabel("Full name", { exact: true }).fill("Reset Tester");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill("saleha123");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
}

async function logout(page: Page) {
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login|\/$/);
}

async function login(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

test("forgot → reset → sign in with new password → delete throwaway account", async ({ page }) => {
  const email = `reset-${Date.now()}@saleha.dev`;
  const newPassword = "brand-new-pass-9";

  await register(page, email);
  await logout(page);

  await page.goto("/login");
  await page.getByRole("link", { name: "Forgot password?" }).click();
  await expect(page).toHaveURL(/\/forgot-password/);

  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByRole("heading", { name: "Check your inbox" })).toBeVisible();

  const resetLink = page.locator('a[href^="/reset-password?token="]');
  await expect(resetLink).toBeVisible();
  await resetLink.click();

  await expect(page).toHaveURL(/\/reset-password\?token=/);
  await page.getByLabel("New password", { exact: true }).fill(newPassword);
  await page.getByLabel("Confirm new password", { exact: true }).fill(newPassword);
  await page.getByRole("button", { name: "Set new password" }).click();

  await expect(page).toHaveURL(/\/login\?reset=1/);
  await expect(page.getByText("Password updated — sign in with your new password.")).toBeVisible();

  await login(page, email, "saleha123");
  await expect(page.getByText("Invalid email or password.")).toBeVisible();

  await login(page, email, newPassword);
  await expect(page).toHaveURL(/\/dashboard/);

  await page.goto("/dashboard/settings");
  await page.getByLabel("Type your email to confirm").fill(email);
  await page.getByLabel("Account password").fill(newPassword);
  await page.getByRole("button", { name: "Delete account" }).click();
  await expect(page).toHaveURL(/\/$/);
});

test("reset link requirements are enforced", async ({ page }) => {
  await page.goto("/reset-password");
  await expect(page.getByText("This link is missing or malformed.")).toBeVisible();

  await page.goto("/forgot-password");
  await page.getByLabel("Email", { exact: true }).fill("nobody-exists@saleha.dev");
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByRole("heading", { name: "Check your inbox" })).toBeVisible();
});
