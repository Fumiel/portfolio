import { defineConfig } from "astro/config";
import react from "@astrojs/react";
import { fsGuard, singletons } from "../../config/dev-server.ts";

export default defineConfig({
  output: "static",
  devToolbar: { enabled: false },
  integrations: [
    react(),
    {
      name: "dev-only-pages",
      hooks: {
        // Pages under dev/ exist only while developing, never in a build.
        "astro:config:setup": ({ command, injectRoute }) => {
          if (command === "dev")
            injectRoute({
              pattern: "/dev/avatar",
              entrypoint: new URL("./dev/avatar.astro", import.meta.url),
            });
        },
      },
    },
  ],
  security: {
    // Astro adds hashes for its own scripts and styles to the built pages.
    csp: {
      directives: [
        "default-src 'self'",
        "img-src 'self' blob: data:",
        "connect-src 'self' blob: data:",
        "object-src 'none'",
      ],
    },
  },
  vite: {
    resolve: { dedupe: singletons },
    server: { strictPort: true, fs: fsGuard("site") },
  },
});
