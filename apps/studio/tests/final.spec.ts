import { test, expect, type Page } from "@playwright/test";
import type { Model } from "@portfolio/avatar/model";
import { names } from "@portfolio/avatar/control";
import { presets } from "@portfolio/avatar/presets";
declare global {
  interface Window {
    rig: Model;
  }
}
const final = process.env.AVATAR_FINAL;
const legacy = process.env.AVATAR_GLB;
test.use({
  video:
    final && process.env.AVATAR_VIDEO === "1"
      ? { mode: "on", size: { width: 1360, height: 850 } }
      : "off",
});
test.skip(!final, "set AVATAR_FINAL to the local E model");

// Loads the model and returns the controls. Every test below starts here, so
// they do not depend on each other and can run in parallel.
async function open(page: Page) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error" || /GL_INVALID|WebGL: INVALID/.test(m.text()))
      errors.push(m.text());
  });
  page.on("request", (r) => {
    if (
      /^https?:/.test(r.url()) &&
      (!r.url().startsWith("http://127.0.0.1:5173/") || r.method() !== "GET")
    )
      errors.push(r.url());
  });
  await page.addInitScript(() =>
    window.addEventListener(
      "studio:loaded",
      (e) => (window.rig = (e as CustomEvent).detail),
    ),
  );
  await page.goto("/?inspect");
  const click = (name: string) =>
    page.getByText(name, { exact: true }).click({ timeout: 5000 });
  const load = async (file: string, count: number) => {
    await page.locator("input[type=file]").setInputFiles(file);
    await page.waitForFunction(
      (n) =>
        window.rig?.available.length === n && window.rig.stats.firstFrame > 0,
      count,
    );
  };
  const slide = (label: string, v: number) =>
    page
      .getByRole("slider", { name: label, exact: true })
      .evaluate((input: HTMLInputElement, v) => {
        Object.getOwnPropertyDescriptor(
          HTMLInputElement.prototype,
          "value",
        )!.set!.call(input, String(v));
        input.dispatchEvent(new Event("input", { bubbles: true }));
      }, v);
  const snap = async (name: string, delay = 500) => {
    await page.waitForTimeout(delay);
    await page.screenshot({ path: "../../.local/final/" + name + ".png" });
  };
  const check = async (name: string, value: number) =>
    await page.waitForFunction(
      ({ name, value }) =>
        window.rig.parts.every(
          (p) =>
            Math.abs(
              p.morphTargetInfluences![p.morphTargetDictionary![name]] - value,
            ) < 0.01,
        ),
      { name, value },
      { timeout: 3000 },
    );
  const reset = async () => {
    await page.getByTitle("リセット").click();
    await click("自動まばたき");
  };
  // Every test ends by checking that nothing failed along the way.
  const finish = async () => {
    expect(errors).toEqual([]);
    expect(
      await page.evaluate(() =>
        document.querySelector("canvas")!.getContext("webgl2")!.getError(),
      ),
    ).toBe(0);
  };
  await load(final!, 21);
  await reset();
  return { click, load, slide, snap, check, reset, finish };
}
test("final model: statistics, presets and yawn", async ({ page }) => {
  const { click, snap, check, finish } = await open(page);
  const stats = await page.evaluate(() => window.rig.stats);
  expect(stats).toMatchObject({
    bytes: 1927076,
    vertices: 16624,
    triangles: 6128,
    sparse: 84,
    maps: 1,
    parts: 2,
  });
  await expect(page.getByText("6,128")).toBeVisible();
  await expect(
    page
      .locator("footer div")
      .filter({ hasText: "Draw calls" })
      .locator("code"),
  ).toHaveText("4");
  await snap("front");
  for (const name of Object.keys(presets)) {
    await click(name);
    await snap(name);
  }
  await click("あくびを再生");
  await check("jawOpen", 0.7);
  await check("jawOpen", 0);
  await finish();
});
test("final model: every slider and linked corners", async ({ page }) => {
  const { click, slide, snap, check, finish } = await open(page);
  await page.locator("summary").nth(2).click();
  const labels = [
    "閉眼",
    "上まぶた ↑",
    "上まぶた ↓",
    "眉全体 ↑",
    "眉全体 ↓",
    "眉頭 ↑",
    "眉尻 ↑",
  ].flatMap((k) => [k + " L", k + " R"]);
  labels.push(
    "口の開閉",
    "口角 ↑ L",
    "口角 ↑ R",
    "口角 ↓ L",
    "口角 ↓ R",
    "横に広げる",
    "すぼめる",
  );
  await page.locator("summary").first().click();
  await page.locator("summary").nth(1).click();
  for (const [i, name] of names.entries()) {
    await slide(labels[i], 0.5);
    await check(name, 0.5);
    if (i === 14) await snap("half");
    await slide(labels[i], 0);
  }
  await click("左右の口角を連動");
  await slide("口の開閉", 0.8);
  await snap("jaw80");
  await slide("口の開閉", 1);
  await check("jawOpen", 1);
  await snap("maximum");
  await slide("口角 ↓ L", 1);
  await check("mouthFrownRight", 1);
  await snap("frown");
  await click("動き");
  for (const angle of [45, 90, -90, -45]) {
    await slide("左右", angle);
    await snap("frown" + angle, 800);
  }
  await finish();
});
test("final model: angles, following and small screen", async ({ page }) => {
  const { click, slide, snap, check, reset, finish } = await open(page);
  await click("通常");
  await page.locator("summary").nth(2).click();
  await slide("口の開閉", 1);
  await snap("oblique");
  await slide("すぼめる", 1);
  await snap("pucker");
  await slide("横に広げる", 1);
  await snap("wide");
  await slide("横に広げる", 0);
  await click("動き");
  await slide("左右", 90);
  await snap("side", 850);
  await page.getByTitle("リセット").click();
  await slide("左右", 180);
  await snap("back", 850);
  await slide("左右", -25);
  await click("頭部のカーソル追従");
  await click("表情");
  await click("大笑い");
  await page.mouse.move(790, 170);
  await snap("combined");
  await page.mouse.move(460, 650);
  await snap("down");
  await click("左ウインク");
  await page.mouse.move(580, 230);
  await snap("blink", 50);
  await reset();
  await check("jawOpen", 0);
  await page.setViewportSize({ width: 390, height: 844 });
  await click("喜び");
  await snap("mobile");
  await page.locator("summary").nth(2).click();
  await page.getByRole("slider", { name: "口の開閉" }).press("End");
  await check("jawOpen", 1);
  await snap("mobile-jaw");
  expect(await page.evaluate(() => document.body.scrollWidth)).toBe(390);
  await finish();
});
test("final model: swap with the legacy model", async ({ page }) => {
  test.skip(!legacy, "set AVATAR_GLB to the local legacy model");
  const { click, load, check, finish } = await open(page);
  await page.evaluate(() => {
    const skin = window.rig.parts[0];
    const mat = window.rig.materials.find((m) => m.name === "skin")!;
    for (const [key, obj] of Object.entries({
      geometry: skin.geometry,
      material: mat,
      texture: mat.map!,
    }))
      obj.addEventListener(
        "dispose",
        () => (document.body.dataset[key] = "released"),
      );
  });
  await load(legacy!, 14);
  await expect(page.getByText("非対応 · 14モーフ版")).toBeVisible();
  await click("大笑い");
  await check("browRaiseLeft", 0.35);
  for (const k of ["geometry", "material", "texture"])
    await expect(page.locator("body")).toHaveAttribute("data-" + k, "released");
  await load(final!, 21);
  await check("jawOpen", 0);
  await finish();
});
