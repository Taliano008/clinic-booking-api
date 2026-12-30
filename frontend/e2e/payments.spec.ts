import { expect, test } from "@playwright/test";
import { bookFirstFreeTime, shot, signUp } from "./helpers";

// scripts.dev decides the simulated result from how the phone number ends.
test("a cancelled M-Pesa prompt can be retried", async ({ page }) => {
  await signUp(page, "0712341111");
  await bookFirstFreeTime(page);
  await page.getByRole("button", { name: /^Pay KES/ }).click();
  await expect(page.getByText("The payment was cancelled on the phone.")).toBeVisible({ timeout: 20_000 });
  await shot(page, "6-failed");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("Check your phone.")).toBeVisible();
  await shot(page, "7-pending");
});

test("a wrong amount is held for review with no retry", async ({ page }) => {
  await signUp(page, "0712342222");
  await bookFirstFreeTime(page);
  await page.getByRole("button", { name: /^Pay KES/ }).click();
  await expect(page.getByText("Staff are checking this payment")).toBeVisible({ timeout: 20_000 });
  await expect(page.getByRole("button", { name: /Pay KES|Try again/ })).toHaveCount(0);
  await shot(page, "8-review");
});
