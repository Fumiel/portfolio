import { test, expect, type Page } from "@playwright/test";

const dev = "http://127.0.0.1:4321";
const built = "http://127.0.0.1:4322";

function watch(page: Page) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    // Two copies of Three.js are only reported as a warning.
    if (m.type() === "error" || /Multiple instances/.test(m.text()))
      errors.push(m.text());
  });
  return errors;
}

test("built page is plain HTML without 3D or Studio code", async ({ page }) => {
  const errors = watch(page);
  const requests: string[] = [];
  page.on("request", (r) => requests.push(r.url()));
  await page.goto(built + "/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Portfolio");
  await expect(page.locator("script[src]")).toHaveCount(0);
  await expect(page.locator("canvas")).toHaveCount(0);
  await expect(
    page.locator('meta[http-equiv="content-security-policy" i]'),
  ).toHaveAttribute("content", /default-src 'self'.*object-src 'none'/);
  expect(
    requests.filter((u) => !u.startsWith(built) && !u.startsWith("data:")),
  ).toEqual([]);
  expect(errors).toEqual([]);
});

test("development pages are missing from the build", async ({ request }) => {
  expect((await request.get(dev + "/dev/avatar")).status()).toBe(200);
  expect((await request.get(built + "/dev/avatar")).status()).toBe(404);
});

test("shared avatar control runs inside the site", async ({ page }) => {
  const errors = watch(page);
  await page.goto(dev + "/dev/avatar");
  await expect(page.locator("canvas")).toBeVisible();
  const weight = () => page.locator("output").innerText().then(Number);
  await page.getByRole("button", { name: "大笑い" }).click();
  await expect.poll(weight).toBeGreaterThan(0.4);
  await page.getByRole("button", { name: "通常" }).click();
  await expect.poll(weight).toBeLessThan(0.01);
  await expect(page.getByRole("alert")).toHaveCount(0);
  expect(errors).toEqual([]);
});
