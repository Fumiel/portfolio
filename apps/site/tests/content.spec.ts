import { expect, test, type Page } from "@playwright/test";
import { claimsBy, content, experience } from "@portfolio/content";
import { source } from "@portfolio/content/source";

const site = "http://127.0.0.1:4322";
const pages = ["/", "/profile", ...content.works.map((w) => w.path)];
const texts = (claims: { text: object }[]) =>
  claims.map((c) =>
    "value" in c.text ? (c.text.value as { ja: string }).ja : "非公開",
  );

/** The page must list exactly these claims under this subject. */
async function expectClaims(
  scope: ReturnType<Page["locator"]>,
  subject: "self" | "team",
  claims: { text: object }[],
) {
  const items = scope.locator(`[data-subject=${subject}] li`);
  await expect(items).toHaveCount(claims.length);
  if (claims.length) await expect(items).toContainText(texts(claims));
}

test.describe("without JavaScript", () => {
  test.use({ javaScriptEnabled: false });

  test("one click leads to the Index and on to every work", async ({
    page,
  }) => {
    for (const work of content.works) {
      await page.goto(site + "/");
      await page.getByRole("link", { name: "プロフィール・実績" }).click();
      await expect(page).toHaveURL(/\/profile\/?$/);
      const title = "value" in work.title ? work.title.value.ja : "";
      await page.getByRole("link", { name: title }).first().click();
      await expect(page).toHaveURL(site + work.path);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
      await page.getByRole("link", { name: "連絡先・資料" }).click();
      await expect(page).toHaveURL(/\/profile\/?#contact$/);
      await expect(page.getByRole("link", { name: "メール" })).toHaveAttribute(
        "href",
        "mailto:contact@example.com",
      );
    }
  });

  test("every page repeats the same claims with the same owner", async ({
    page,
  }) => {
    await page.goto(site + "/");
    for (const work of experience.works) {
      const scope = page.locator(`[data-work=${work.id}]`);
      await expectClaims(scope, "self", work.own);
      await expectClaims(scope, "team", work.team);
    }
    await page.goto(site + "/profile");
    for (const work of content.works) {
      const scope = page.locator(`[data-work=${work.id}]`);
      await expectClaims(scope, "self", claimsBy(work, "self"));
      await expectClaims(scope, "team", claimsBy(work, "team"));
    }
    for (const work of content.works) {
      await page.goto(site + work.path);
      const scope = page.locator("main");
      await expectClaims(scope, "self", claimsBy(work, "self"));
      await expectClaims(scope, "team", claimsBy(work, "team"));
    }
  });

  test("missing, private and absent information read differently", async ({
    page,
  }) => {
    const section = (name: string) =>
      page.locator("section").filter({
        has: page.getByRole("heading", { name, exact: true }),
      });
    await page.goto(site + "/research/sample-agent-study/");
    await expect(section("今後の課題")).toContainText("未入力");
    await expect(page.locator("dl")).toContainText("該当なし（個人で実施）");
    await page.goto(site + "/projects/sample-robot/");
    await expect(section("失敗と修正")).toContainText("非公開");
    await expect(section("今後の課題")).toContainText("該当なし");
  });
});

test("pages are marked as sample data and stay free of scripts", async ({
  page,
}) => {
  const requests: string[] = [];
  page.on("request", (r) => requests.push(r.url()));
  for (const path of pages) {
    await page.goto(site + path);
    await expect(page.locator(".notice")).toContainText("仮データ");
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute(
      "content",
      "noindex",
    );
    await expect(page.locator("script, canvas")).toHaveCount(0);
  }
  expect(
    requests.filter((u) => !u.startsWith(site) && !u.startsWith("data:")),
  ).toEqual([]);
});

test("internal links and their targets exist", async ({ page, request }) => {
  const seen = new Set<string>();
  for (const path of [...pages, "/sample/resume-ja/"]) {
    await page.goto(site + path);
    for (const link of await page.locator("a").all())
      seen.add(new URL((await link.getAttribute("href"))!, page.url()).href);
  }
  const internal = [...seen].filter((u) => u.startsWith(site));
  expect(internal.length).toBeGreaterThan(pages.length);
  for (const url of internal) {
    const response = await request.get(url);
    expect(response.status(), url).toBe(200);
    const { hash } = new URL(url);
    if (hash) expect(await response.text()).toContain(`id="${hash.slice(1)}"`);
  }
});

test("private works and values are not delivered", async ({ request }) => {
  const secret = source.works.filter((w) => w.audience === "private");
  expect(secret.length).toBeGreaterThan(0);
  for (const { id } of secret)
    for (const kind of ["projects", "research"])
      expect((await request.get(`${site}/${kind}/${id}/`)).status()).toBe(404);
  for (const path of pages) {
    const html = await (await request.get(site + path)).text();
    expect(html).not.toContain("PRIVATE-TEST-");
    for (const { id } of secret) expect(html).not.toContain(id);
  }
});

for (const width of [1360, 390, 320])
  test(`nothing is cut off at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    for (const path of pages) {
      await page.goto(site + path);
      for (const name of ["", "Maximiliana Featherstonehaugh-Montgomery"]) {
        if (name)
          await page
            .locator("h1")
            .evaluate((h, n) => (h.textContent = n), name);
        const overflow = await page.evaluate(
          () =>
            document.documentElement.scrollWidth -
            document.documentElement.clientWidth,
        );
        expect(overflow, `${path} ${name}`).toBeLessThanOrEqual(0);
      }
      await page.evaluate(() => scrollTo(0, document.body.scrollHeight));
      const link = page
        .locator("header")
        .getByRole("link", { name: "プロフィール・実績" });
      await expect(link).toBeInViewport({ ratio: 1 });
      expect((await link.boundingBox())!.height).toBeGreaterThanOrEqual(44);
    }
  });

test("the Index can be reached and read with the keyboard", async ({
  page,
}) => {
  const focused = page.locator(":focus");
  await page.goto(site + "/");
  await page.keyboard.press("Tab");
  await expect(focused).toHaveText("本文へ移動");
  await expect(focused).toBeInViewport();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(focused).toContainText("プロフィール・実績");
  await expect(focused).toHaveCSS("outline-style", "solid");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/profile\/?$/);
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await expect(focused).toHaveText("GitHub");
});
