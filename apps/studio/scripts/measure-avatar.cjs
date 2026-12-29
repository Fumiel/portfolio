const { chromium } = require("@playwright/test");
(async () => {
  const browser = await chromium.launch({
    channel: "msedge",
    headless: false,
    args: [
      "--enable-precise-memory-info",
      "--disable-background-networking",
      "--disable-sync",
    ],
  });
  try {
    const page = await browser.newPage({
      viewport: { width: 1360, height: 850 },
    });
    await page.addInitScript(() => {
      window.addEventListener("studio:loaded", (e) => (window.rig = e.detail));
      window.addEventListener(
        "studio:renderer",
        (e) => (window.info = e.detail),
      );
    });
    await page.goto("http://127.0.0.1:5173/?inspect");
    const cdp = await page.context().newCDPSession(page);
    const read = async () =>
      page.evaluate(() => ({
        load: rig.stats.ms,
        first: rig.stats.firstFrame,
        ...info.memory,
        calls: info.render.calls,
        tri: info.render.triangles,
        heap: performance.memory.usedJSHeapSize / 1048576,
        err: document.querySelector("canvas").getContext("webgl2").getError(),
      }));
    for (let i = 0; i < 10; i++) {
      await page.evaluate(() => (window.rig = null));
      await page
        .locator("input[type=file]")
        .setInputFiles(
          process.env.USERPROFILE +
            "/portfolio-assets/analysis/head-mouth02/B_mouth_jaw.glb",
        );
      await page.waitForFunction(() => window.rig?.stats.firstFrame > 0);
      await page.waitForTimeout(400);
      await cdp.send("HeapProfiler.collectGarbage");
      console.log(i + 1, JSON.stringify(await read()));
      if (!i)
        console.log(
          browser.version(),
          await page.evaluate(() => {
            let gl = document.querySelector("canvas").getContext("webgl2");
            return gl.getParameter(
              gl.getExtension("WEBGL_debug_renderer_info")
                .UNMASKED_RENDERER_WEBGL,
            );
          }),
        );
    }
    for (let i = 0; i < 3; i++)
      console.log(
        await page.evaluate(async () => {
          const { select, set } = await import(
            performance
              .getEntriesByType("resource")
              .find((e) => e.name.includes("/src/store.ts")).name
          );
          set({ headFollow: true, eyeFollow: true });
          const names = ["喜び", "大笑い", "驚き", "怒り", "得意げ", "あくび"];
          let t = performance.now(),
            j = -1,
            jaw = 0,
            head = 0,
            frames = info.render.frame;
          return await new Promise((resolve) => {
            function step(now) {
              const dt = now - t;
              if (dt >= 0 && Math.floor(dt / 600) !== j) {
                j = Math.floor(dt / 600);
                select(names[j % 6]);
                set({
                  yaw: Math.sin(j) * 43,
                  pitch: Math.sin(j * 2) * 11,
                  LeftY: Math.sin(j) * 12,
                  RightY: Math.sin(j) * 12,
                });
              }
              jaw = Math.max(
                jaw,
                rig.parts[0].morphTargetInfluences[
                  rig.parts[0].morphTargetDictionary.jawOpen
                ],
              );
              head = Math.max(head, Math.abs(rig.root.rotation.y));
              if (dt >= 6000)
                resolve([
                  (1000 * (info.render.frame - frames)) / dt,
                  dt / (info.render.frame - frames),
                  info.render.calls,
                  info.render.triangles,
                  jaw,
                  head,
                ]);
              else requestAnimationFrame(step);
            }
            requestAnimationFrame(step);
          });
        }),
      );
    console.log(await read());
  } finally {
    await browser.close();
  }
})();
