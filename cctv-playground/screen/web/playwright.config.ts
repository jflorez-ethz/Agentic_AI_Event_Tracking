import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

// The server of the tests reads the sample only (settings.test.yaml) and keeps its data under screen/web/.test-data.
// --no-model: a report draft that reaches the server fails with a reason. No browser test can call a model.
const root = path.resolve(import.meta.dirname, "../..");

export default defineConfig({
  testDir: "tests",
  workers: 1,
  fullyParallel: false,
  reporter: "list",
  use: { baseURL: "http://127.0.0.1:8791" },
  // channel "chromium" is the full Chromium in new headless mode: axe-core never finishes in the headless shell.
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], channel: "chromium" } }],
  webServer: {
    command: ".venv/bin/python -m screen.server --settings screen/tests/fixtures/settings.test.yaml --port 8791 --data-dir screen/web/.test-data --no-model",
    cwd: root,
    url: "http://127.0.0.1:8791/api/health",
    reuseExistingServer: false,
  },
});
