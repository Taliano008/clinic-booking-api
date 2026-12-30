import { expect, test } from "@playwright/test";
import { bookFirstFreeTime, shot, signUp, timeButtons } from "./helpers";

test("sign up, book, pay, reschedule and cancel", async ({ page }) => {
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(e.message));

  await signUp(page, "0712345678");
  await bookFirstFreeTime(page);
  const times = timeButtons(page);

  await page.getByRole("button", { name: /^Pay KES/ }).click();
  await expect(page.getByText("Check your phone.")).toBeVisible();
  await expect(page.getByText(/KES 200 paid/)).toBeVisible({ timeout: 20_000 });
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
