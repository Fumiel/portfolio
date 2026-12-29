import { test, expect, type Page } from "@playwright/test";
import { names, required } from "@portfolio/avatar/control";
import { syntheticGlb } from "@portfolio/avatar/testing/synthetic-glb";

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

// The development page. "kind" tells the placeholder from a local model.
async function open(page: Page) {
  const errors = watch(page);
  const requests: string[] = [];
  page.on("request", (r) => requests.push(r.url()));
  await page.goto(dev + "/dev/avatar");
  const status = page.getByRole("status");
  const press = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  return {
    errors,
    status,
    press,
    is: async (phase: string, kind?: string) => {
      await expect(status).toHaveAttribute("data-phase", phase);
      if (kind) await expect(status).toHaveAttribute("data-kind", kind);
    },
    pick: (buffer: Buffer, name = "mock.glb") =>
      page
        .locator("input[type=file]")
        .setInputFiles({ name, mimeType: "model/gltf-binary", buffer }),
    jaw: () => page.getByLabel("口の開き").innerText().then(Number),
    // The text and links never depend on the head.
    readable: async () => {
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.getByRole("link")).toBeVisible();
    },
    finish: () => {
      expect(errors).toEqual([]);
      expect(
        requests.filter((u) => !u.startsWith(dev) && !/^(data|blob):/.test(u)),
      ).toEqual([]);
      expect(requests.filter((u) => /\.glb/i.test(u))).toEqual([]);
    },
  };
}
const mock = (keys: readonly string[] = names) =>
  Buffer.from(syntheticGlb(keys));

test("the placeholder is visible and follows the shared control", async ({
  page,
}) => {
  const { is, press, jaw, finish } = await open(page);
  await is("ready", "placeholder");
  const canvas = page.locator("canvas");
  await expect(canvas).toBeVisible();
  const colors = async () => {
    const png = (await canvas.screenshot()).toString("base64");
    return page.evaluate(async (data) => {
      const image = new Image();
      image.src = "data:image/png;base64," + data;
      await image.decode();
      const { width, height } = image;
      const context = new OffscreenCanvas(width, height).getContext("2d")!;
      context.drawImage(image, 0, 0);
      const pixels = context.getImageData(0, 0, width, height).data;
      return new Set(new Uint32Array(pixels.buffer)).size;
    }, png);
  };
  await expect.poll(colors).toBeGreaterThan(50);
  await press("大笑い");
  await expect.poll(jaw).toBeGreaterThan(0.4);
  await press("通常");
  await expect.poll(jaw).toBeLessThan(0.01);
  await expect(page.getByRole("alert")).toHaveCount(0);
  finish();
});

test("bad files keep the current head and leave a way back", async ({
  page,
}) => {
  const { is, pick, press, readable, finish } = await open(page);
  await is("ready", "placeholder");
  const alert = page.getByRole("alert");
  await pick(Buffer.alloc(24));
  await is("error", "placeholder");
  await expect(alert).toContainText("GLB ファイルを選択");
  await pick(mock().subarray(0, 200));
  await expect(alert).toContainText("壊れている");
  await pick(mock(required.slice(1)));
  await expect(alert).toContainText("14モーフ");
  await expect(page.locator("canvas")).toBeVisible();
  await readable();
  await pick(mock(required));
  await is("ready", "local");
  await expect(alert).toHaveCount(0);
  await expect(page.getByText("口・顎は非対応")).toBeVisible();
  await pick(mock());
  await expect(page.getByText("口・顎は非対応")).toHaveCount(0);
  await press("読み直す");
  await is("ready", "local");
  finish();
});

test("a picked model returns after a reload until it is forgotten", async ({
  page,
}) => {
  const { is, pick, press, status, finish } = await open(page);
  await is("ready", "placeholder");
  await pick(mock(), "kept.glb");
  await is("ready", "local");
  await pick(Buffer.alloc(24), "broken.glb");
  await is("error", "local");
  await page.reload();
  await is("ready", "local");
  await expect(status).toContainText("kept.glb");
  await press("保存を消して代替形状に戻す");
  await is("ready", "placeholder");
  await page.reload();
  await is("ready", "placeholder");
  finish();
});

test("slow loads can be cancelled, replaced and left behind", async ({
  page,
}) => {
  const { is, pick, press, status, readable, finish } = await open(page);
  await is("ready", "placeholder");
  const slow = page.getByRole("checkbox");
  await slow.check();
  await pick(mock(), "first.glb");
  await is("loading", "placeholder");
  await readable();
  await press("読み込みを中止");
  await is("ready", "placeholder");
  // The second choice wins although the first one was still running.
  await pick(mock(), "second.glb");
  await is("loading", "placeholder");
  await slow.uncheck();
  await pick(mock(), "third.glb");
  await is("ready", "local");
  // Leaving the screen stops the load, and coming back starts a new one.
  await slow.check();
  await pick(mock(), "fourth.glb");
  await is("loading", "local");
  await press("本文だけの画面へ移る");
  await expect(status).toHaveCount(0);
  await expect(page.locator("canvas")).toHaveCount(0);
  await readable();
  await page.waitForTimeout(3300);
  await expect(page.locator("canvas")).toHaveCount(0);
  await press("頭部のある画面へ戻る");
  await is("loading");
  await is("ready", "local");
  await expect(status).toContainText("fourth.glb");
  finish();
});

test("loading again does not pile up renderer resources", async ({ page }) => {
  const { is, press, finish } = await open(page);
  await is("ready", "placeholder");
  const resources = page.getByLabel("描画資源");
  await expect(resources).toContainText(/geometry [1-9]/);
  // The first frames still add the lighting.
  await page.waitForTimeout(500);
  const before = await resources.innerText();
  for (let i = 0; i < 8; i++) {
    await press("読み直す");
    await is("ready", "placeholder");
  }
  await page.waitForTimeout(500);
  await expect(resources).toHaveText(before);
  finish();
});

for (const [when, allowed, phase] of [
  ["at all", 0, "unsupported"],
  ["when the renderer starts", 1, "error"],
] as const)
  test(`text and links stay without WebGL ${when}`, async ({ page }) => {
    await page.addInitScript((allowed) => {
      const original = HTMLCanvasElement.prototype.getContext;
      let used = 0;
      HTMLCanvasElement.prototype.getContext = function (
        this: HTMLCanvasElement,
        ...args: unknown[]
      ) {
        if (String(args[0]).startsWith("webgl") && used++ >= allowed)
          return null;
        return original.apply(this, args as never);
      } as never;
    }, allowed);
    const { is, readable } = await open(page);
    await is(phase);
    await expect(page.locator("canvas")).toHaveCount(0);
    await readable();
    await page.getByRole("link").click();
    await expect(page).toHaveURL(dev + "/");
  });

// Only on a PC that has the model. Its images stay in .local, outside Git.
test("local real model: first view, expressions and reload", async ({
  page,
}) => {
  const file = process.env.AVATAR_FINAL;
  test.skip(!file, "set AVATAR_FINAL to the local model");
  const { is, press, jaw, finish } = await open(page);
  await is("ready", "placeholder");
  const snap = async (name: string) => {
    await page.waitForTimeout(600);
    await page
      .locator("canvas")
      .screenshot({ path: "../../.local/site/" + name + ".png" });
  };
  for (const name of ["通常", "驚き", "怒り", "大笑い", "あくび"]) {
    await press(name);
    await snap("placeholder-" + name);
  }
  await page.locator("input[type=file]").setInputFiles(file!);
  await is("ready", "local");
  await page.reload();
  await is("ready", "local");
  await expect(page.getByRole("status")).toContainText("B_mouth_jaw.glb");
  for (const name of ["通常", "大笑い"]) {
    await press(name);
    await snap("real-" + name);
  }
  await expect.poll(jaw).toBeGreaterThan(0.4);
  const resources = page.getByLabel("描画資源");
  const before = await resources.innerText();
  for (let i = 0; i < 5; i++) {
    await press("読み直す");
    await is("ready", "local");
  }
  await page.waitForTimeout(500);
  await expect(resources).toHaveText(before);
  await press("保存を消して代替形状に戻す");
  await is("ready", "placeholder");
  finish();
});
