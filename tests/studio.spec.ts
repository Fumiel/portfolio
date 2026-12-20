import { test, expect, type Page } from "@playwright/test";
import type { Model } from "../src/avatar/model";
import { names, required } from "../src/avatar/control";

declare global {
  interface Window {
    rig: Model;
  }
}
async function setup(page: Page) {
  await page.addInitScript(() =>
    window.addEventListener(
      "studio:loaded",
      (e) => (window.rig = (e as CustomEvent).detail),
    ),
  );
  await page.goto("/?inspect");
}
function mock(keys = names) {
  const j = {
    asset: { version: "2.0" },
    scenes: [{ nodes: [0] }],
    nodes: [
      { name: "head_root", children: [1, 2, 3] },
      { name: "eye_L" },
      { name: "eye_R" },
      { name: "head", mesh: 0 },
    ],
    meshes: [
      {
        extras: { targetNames: keys },
        primitives: [
          {
            attributes: { POSITION: 0 },
            targets: keys.map(() => ({ POSITION: 0 })),
          },
        ],
      },
    ],
    accessors: [
      {
        componentType: 5126,
        count: 3,
        type: "VEC3",
        min: [0, 0, 0],
        max: [0, 0, 0],
      },
    ],
  };
  const data = Buffer.from(JSON.stringify(j) + "   ");
  const buffer = Buffer.alloc(20 + data.length - (data.length % 4));
  [0x46546c67, 2, buffer.length, buffer.length - 20, 0x4e4f534a].forEach(
    (n, i) => buffer.writeUInt32LE(n, i * 4),
  );
  data.copy(buffer, 20);
  return { name: "mock.glb", mimeType: "model/gltf-binary", buffer };
}
test("file handling, pose and reset without private assets", async ({
  page,
}) => {
  await setup(page);
  const file = page.locator("input[type=file]");
  await file.setInputFiles({ ...mock(), buffer: Buffer.alloc(24) });
  await expect(page.getByRole("alert")).toBeVisible();
  await file.setInputFiles(mock(required.slice(1)));
  await expect(page.getByRole("alert")).toContainText("14モーフ");
  await file.setInputFiles(mock(required));
  await expect(page.getByText("非対応 · 14モーフ版")).toBeVisible();
  await file.setInputFiles(mock([...required, "jawOpen"]));
  await page.locator("summary").nth(2).click();
  await expect(page.getByText("口の開閉")).toBeVisible();
  await expect(page.getByText("すぼめる")).toHaveCount(0);
  await file.setInputFiles(mock([...names].reverse()));
  await expect(page.getByText("すぼめる")).toBeVisible();
  await page.getByText("大笑い", { exact: true }).click();
  await expect.poll(() => weight(page, "jawOpen")).toBeGreaterThan(0.4);
  await expect(page.locator("canvas")).toBeVisible();
  await page.getByText("疑問", { exact: true }).click();
  await expect.poll(() => weight(page, "browRaiseLeft")).toBeGreaterThan(0.9);
  await page.getByTitle("リセット").click();
  await expect.poll(() => weight(page, "browRaiseLeft")).toBeLessThan(0.01);
  await page.getByTitle("拡大").click();
  await expect(page.getByText("110%")).toBeVisible();
  await page.getByText("動き", { exact: true }).click();
  await page.getByRole("switch", { name: "カメラ注視" }).click();
  await expect(
    page.getByRole("switch", { name: "視線のカーソル追従" }),
  ).toHaveAttribute("aria-checked", "false");
  await page.setViewportSize({ width: 360, height: 740 });
  expect(await page.evaluate(() => document.body.scrollWidth)).toBe(360);
});
function weight(page: Page, key: string) {
  return page.evaluate((k) => {
    const p = window.rig.parts[0];
    return p.morphTargetInfluences![p.morphTargetDictionary![k]];
  }, key);
}
const file = process.env.AVATAR_GLB;
test.use({
  video:
    file && process.env.AVATAR_VIDEO === "1"
      ? { mode: "on", size: { width: 1360, height: 850 } }
      : "off",
});
test.describe("private", () => {
  test.skip(!file, "AVATAR_GLB is optional");

  test("inspect and exercise model", async ({ page }) => {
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
    await setup(page);
    const load = () => page.locator("input[type=file]").setInputFiles(file!);
    const click = (name: string) =>
      page.getByText(name, { exact: true }).click({ timeout: 5000 });
    const slide = async (name: string, v: number) => {
      await page
        .locator("label.range")
        .filter({ has: page.getByText(name, { exact: true }) })
        .locator("input")
        .evaluate((el: HTMLInputElement, value) => {
          Object.getOwnPropertyDescriptor(
            HTMLInputElement.prototype,
            "value",
          )!.set!.call(el, String(value));
          el.dispatchEvent(new Event("input", { bubbles: true }));
        }, v);
    };
    const snap = async (name: string, delay = 600) => {
      await page.waitForTimeout(delay);
      await page.screenshot({ path: ".local/legacy-review/" + name + ".png" });
    };
    await load();
    await expect(page.getByText("5,684")).toBeVisible();
    await click("自動まばたき");
    await snap("desktop", 2000);
    console.log(await page.locator("footer").innerText());
    const info = await page.evaluate(() => {
      const gl = document.querySelector("canvas")!.getContext("webgl2")!;
      const ext = gl.getExtension("WEBGL_debug_renderer_info");
      const rig = window.rig;
      return {
        gpu: ext && gl.getParameter(ext.UNMASKED_RENDERER_WEBGL),
        stats: rig.stats,
        parts: rig.parts.map((p) => [
          Object.keys(p.morphTargetDictionary!).length,
          p.geometry.morphAttributes.position?.length,
          p.geometry.morphAttributes.normal?.length,
        ]),
        texture: rig.materials.map((m) => [
          m.name,
          (m.map?.image as ImageBitmap)?.width,
          (m.map?.image as ImageBitmap)?.height,
        ]),
      };
    });
    console.log(info);
    expect(info.stats.sparse).toBe(56);
    expect(info.parts).toEqual([
      [14, 14, 14],
      [14, 14, 14],
    ]);
    for (const n of [
      "驚き",
      "怒り",
      "困惑",
      "疑問",
      "集中",
      "眠そう",
      "通常",
    ]) {
      await click(n);
      await snap(n);
      if (n === "驚き") {
        await click("目を見開く（lidUp 0.45）");
        await snap("brows");
        expect(await weight(page, "lidUpLeft")).toBeLessThan(0.01);
      }
    }
    await slide("閉じて開く", 800);
    for (const n of ["左ウインク", "右ウインク", "両目"]) {
      const blink = page.waitForFunction(
        (side) => {
          const w = window.rig.parts[0].morphTargetInfluences!;
          return side === 2
            ? w[0] > 0.8 && w[1] > 0.8
            : w[side] > 0.8 && w[1 - side] < 0.1;
        },
        ["左ウインク", "右ウインク", "両目"].indexOf(n),
        { timeout: 5000 },
      );
      await click(n);
      await blink;
      await snap(n, 0);
      await page.waitForTimeout(850);
    }
    await page.locator("summary").first().click();
    await slide("閉眼 L", 1);
    await slide("閉眼 R", 1);
    await snap("closed", 1200);
    const count = await page.evaluate(() => {
      const m = window.rig.parts[0],
        g = m.geometry;
      const a = m.position.clone(),
        b = a.clone(),
        c = a.clone();
      let zero = 0,
        opened = 0;
      for (let i = 0; i < g.index!.count; i += 3) {
        const [x, y, z] = [0, 1, 2].map((j) => g.index!.getX(i + j));
        const pos = g.attributes.position;
        a.fromBufferAttribute(pos, x);
        b.fromBufferAttribute(pos, y);
        c.fromBufferAttribute(pos, z);
        if (b.sub(a).cross(c.sub(a)).lengthSq() === 0) {
          zero++;
          m.getVertexPosition(x, a);
          m.getVertexPosition(y, b);
          m.getVertexPosition(z, c);
          if (b.sub(a).cross(c.sub(a)).lengthSq() > 1e-18) opened++;
        }
      }
      return { zero, opened };
    });
    console.log(count);
    expect(count.opened).toBeGreaterThan(0);
    await click("通常");
    await page.locator("summary").nth(1).click();
    await slide("眉全体 ↑ L", 0.8);
    await expect
      .poll(() => weight(page, "browRaiseLeft"))
      .toBeGreaterThan(0.78);
    expect(
      await page.evaluate(() =>
        window.rig.parts.every(
          (p) =>
            p.morphTargetInfluences![p.morphTargetDictionary!.browRaiseLeft] >
            0.78,
        ),
      ),
    ).toBe(true);
    await click("疑問");
    await click("動き");
    await slide("左右", 28);
    await slide("ゲイン", 0.85);
    await click("頭部のカーソル追従");
    await page.mouse.move(840, 200);
    await snap("follow");
    expect(
      await page.evaluate(() => window.rig.eyes.Left.rotation.y),
    ).toBeGreaterThan(0.2);
    await click("カメラ注視");
    await snap("camera");
    expect(
      await page.evaluate(() => window.rig.eyes.Left.rotation.y),
    ).toBeLessThan(-0.2);
    await click("正面");
    await slide("Left X", -20);
    await slide("Right Y", 14);
    await snap("independent");
    expect(await weight(page, "lidUpRight")).toBeGreaterThan(0.5);
    await click("照明");
    await slide("髪", 0.1);
    await slide("肌", 0.32);
    await slide("眼球", 0.08);
    await slide("光の方向", 42);
    await slide("環境反射", 1);
    await slide("露出", 1.12);
    await slide("照明強度", 2.8);
    await page.locator("input[type=color]").fill("#243348");
    await snap("light");
    expect(
      await page.evaluate(
        () => window.rig.materials.find((m) => m.name === "hair")!.roughness,
      ),
    ).toBe(0.1);
    await page.getByTitle("リセット").click();
    await click("動き");
    await slide("左右", -22);
    await click("表情");
    await click("驚き");
    await page.mouse.move(800, 270);
    await snap("combined");
    await page.waitForFunction(
      () => window.rig.parts[0].morphTargetInfluences![0] > 0.45,
      undefined,
      { timeout: 9000 },
    );
    await page.getByTitle("リセット").click();
    await click("自動まばたき");
    await page.mouse.move(0, 0);
    await page.setViewportSize({ width: 390, height: 844 });
    await snap("mobile", 2200);
    console.log(await page.locator("footer").innerText());
    expect(await page.evaluate(() => document.body.scrollWidth)).toBe(390);
    await page.evaluate(() =>
      window.rig.parts[0].geometry.addEventListener(
        "dispose",
        () => (document.body.dataset.released = "yes"),
      ),
    );
    await load();
    await expect(page.locator("body")).toHaveAttribute("data-released", "yes");
    await expect(page.getByText("5,684")).toBeVisible();
    expect(errors).toEqual([]);
    expect(
      await page.evaluate(() =>
        document.querySelector("canvas")!.getContext("webgl2")!.getError(),
      ),
    ).toBe(0);
  });
});
