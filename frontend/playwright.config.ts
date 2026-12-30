import { existsSync } from "node:fs";
import { defineConfig, devices } from "@playwright/test";

const python = existsSync("../.venv/Scripts") ? ".venv\\Scripts\\python" : "python";

export default defineConfig({
  testDir: "e2e",
  workers: 1, // tests share one database and book from the same slots
  // A device time zone far from Nairobi shows that clinic time is used throughout.
  use: { ...devices["Pixel 7"], baseURL: "http://127.0.0.1:8000", timezoneId: "America/New_York", screenshot: "only-on-failure" },
  webServer: {
    command: `${python} -m scripts.dev`,
    cwd: "..",
    url: "http://127.0.0.1:8000/health",
    reuseExistingServer: true,
  },
});
