import { expect, type Page } from "@playwright/test";

export const shot = async (page: Page, name: string) => {
  if (!process.env.SHOTS) return;
  await page.waitForTimeout(600); // let animations settle
  await page.screenshot({ path: `${process.env.SHOTS}/${name}.png` });
};

export async function signUp(page: Page, phone: string) {
  await page.goto("/app/");
  await page.getByLabel("Email").fill(`e2e-${Date.now()}-${phone}@example.com`);
  await page.getByRole("button", { name: "Send code" }).click();
  const code = await page.getByText("Your code is").locator("strong").innerText();
  await page.getByLabel("6-digit code").fill(code);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByLabel("Full name").fill("Test Visitor");
  await page.getByLabel(/M-Pesa phone/).fill(phone);
  await page.getByRole("button", { name: "Create my account" }).click();
  await expect(page.getByRole("heading", { name: "Hello, Test Visitor" })).toBeVisible();
}

export const timeButtons = (page: Page) => page.getByRole("button", { name: /^\d\d:\d\d$/ });

/** From the home screen: book with Dr. Amina and open the new visit. */
export async function bookFirstFreeTime(page: Page) {
  await page.getByRole("link", { name: "Book a visit" }).click();
  await page.getByRole("button", { name: /Dr. Amina/ }).click();
  const dates = page.getByRole("group", { name: "Date" }).getByRole("button");
  const times = timeButtons(page);
  const empty = page.getByText("No free times on this day");
  // The first later day with free times, waiting for each day to load.
  for (let i = 2; i < 12; i++) {
    const loaded = page.waitForResponse((r) => r.url().includes("/availability"));
    await dates.nth(i).click();
    await loaded;
    await expect(times.first().or(empty)).toBeVisible();
    if (await times.first().isVisible()) break;
  }
  await shot(page, "2-times");
  await times.first().click();
  await shot(page, "3-confirm");
  await page.getByRole("button", { name: "Book this time" }).click();
  await expect(page.getByRole("heading", { name: "You're booked" })).toBeVisible();
  await page.getByRole("link", { name: "View visit and pay deposit" }).click();
}
