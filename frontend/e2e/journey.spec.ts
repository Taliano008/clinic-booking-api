import { expect, test, type Page } from "@playwright/test";

const shot = (page: Page, name: string) =>
  process.env.SHOTS ? page.screenshot({ path: `${process.env.SHOTS}/${name}.png` }) : null;

test("sign up, book, pay, reschedule and cancel", async ({ page }) => {
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(e.message));

  await page.goto("/app/");
  await page.getByLabel("Email").fill(`e2e-${Date.now()}@example.com`);
  await shot(page, "1-sign-in");
  await page.getByRole("button", { name: "Send code" }).click();
  const code = await page.getByText("Your code is").locator("strong").innerText();
  await page.getByLabel("6-digit code").fill(code);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByLabel("Full name").fill("Test Visitor");
  await page.getByLabel(/M-Pesa phone/).fill("0712345678");
  await page.getByRole("button", { name: "Create my account" }).click();
  await expect(page.getByRole("heading", { name: "Hello, Test Visitor" })).toBeVisible();

  await page.getByRole("link", { name: "Book a visit" }).click();
  await page.getByRole("button", { name: /Dr. Amina/ }).click();
  const dates = page.getByRole("group", { name: "Date" }).getByRole("button");
  const times = page.getByRole("button", { name: /^\d\d:\d\d$/ });
  // Pick the first later day with free times, waiting for each day to load.
  const empty = page.getByText("No free times on this day");
  for (let i = 2; i < 12; i++) {
    const date = dates.nth(i);
    const loaded = page.waitForResponse((r) => r.url().includes("/availability"));
    await date.click();
    await loaded;
    await expect(times.first().or(empty)).toBeVisible();
    if (await times.first().isVisible()) break;
  }
  await page.waitForTimeout(600);
  await shot(page, "2-times");
  await times.first().click();
  await page.waitForTimeout(600);
  await shot(page, "3-confirm");
  await page.getByRole("button", { name: "Book this time" }).click();
  await expect(page.getByRole("heading", { name: "You're booked" })).toBeVisible();

  await page.getByRole("link", { name: "View visit and pay deposit" }).click();
  await page.getByRole("button", { name: /^Pay KES/ }).click();
  await expect(page.getByText("Check your phone.")).toBeVisible();
  await expect(page.getByText(/KES 200 paid/)).toBeVisible({ timeout: 20_000 });
  await page.waitForTimeout(500);
  await shot(page, "4-paid");

  await page.getByRole("link", { name: "Reschedule" }).click();
  await times.nth(2).click();
  await page.getByRole("button", { name: "Move visit" }).click();
  await expect(page.getByRole("button", { name: "Cancel visit" })).toBeVisible();

  await page.getByRole("button", { name: "Cancel visit" }).click();
  await expect(page.getByText("Refunds are not automatic")).toBeVisible();
  await page.getByLabel("Why are you cancelling?").fill("Feeling better");
  await page.getByRole("button", { name: "Yes, cancel visit" }).click();
  await expect(page.getByText("Reason: Feeling better")).toBeVisible();

  await page.getByRole("navigation").getByRole("link", { name: "Visits" }).click();
  await page.getByRole("button", { name: "Past and cancelled" }).click();
  await expect(page.getByText("Cancelled", { exact: true })).toBeVisible();
  await shot(page, "5-visits");
  expect(problems).toEqual([]);
});
