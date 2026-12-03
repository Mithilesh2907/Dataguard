import { test, expect } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/v1/alerts/sync", (r) =>
    r.fulfill({ json: { open: 0, processed: 0 } }),
  );
});

test("public status displays the backend response", async ({ page }) => {
  await page.route("**/api/v1/health", (r) =>
    r.fulfill({ json: { status: "ok", databricks: "unconfigured" } }),
  );
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Sign in", exact: true }),
  ).toBeVisible();
  await page.getByText("Connection status", { exact: true }).click();
  await expect(page.getByText(/Databricks · unconfigured/)).toBeVisible();
  await page.getByRole("button", { name: "Create a local account" }).click();
  await expect(
    page.getByRole("heading", { name: "Create account", exact: true }),
  ).toBeVisible();
});

test("public health failure can be retried", async ({ page }) => {
  let attempts = 0;
  await page.route("**/api/v1/health", (route) =>
    ++attempts === 1
      ? route.fulfill({ status: 503, body: "Unavailable" })
      : route.fulfill({ json: { status: "ok", databricks: "unverified" } }),
  );
  await page.goto("/");
  await page.getByText("Connection status", { exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("503");
  await page.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(page.getByText(/Databricks · unverified/)).toBeVisible();
});

test("authenticated navigation, paging and expiry", async ({ page }) => {
  const email = process.env.DG_UI_TEST_EMAIL,
    password = process.env.DG_UI_TEST_PASSWORD;
  test.skip(
    !email || !password,
    "Requires a manually prepared local DataGuard test account",
  );
  // Authentication uses the local backend. List data is intercepted browser-side.
  await page.route("**/api/v1/datasets?*", (route) => {
    const name =
      new URL(route.request().url()).searchParams.get("offset") === "0"
        ? "First source"
        : "Next source";
    return route.fulfill({
      json: {
        items: [
          {
            id: name,
            name,
            description: "",
            created_at: "2025-01-01T00:00:00Z",
          },
        ],
        offset: 0,
        limit: 1,
        has_more: name === "First source",
      },
    });
  });
  await page.route("**/api/v1/settings", (r) =>
    r.fulfill({
      json: {
        defaults: { page_size: 1 },
        databricks: "unconfigured",
        schedule_enabled: false,
      },
    }),
  );
  await page.goto("/datasets");
  await page.getByLabel("Email", { exact: true }).fill(email!);
  await page.getByLabel("Password", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("link", { name: "First source" })).toBeVisible();
  await page.getByRole("button", { name: "Next page" }).click();
  await expect(page.getByRole("link", { name: "Next source" })).toBeVisible();
  await page.getByText("Register dataset", { exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Register and upload" }),
  ).toBeDisabled();
  await page.route("**/api/v1/auth/me", (r) =>
    r.fulfill({ status: 401, json: { error: { message: "Session expired" } } }),
  );
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Sign in", exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("session expired");
});

test("unchanged upload reuses its key and opens the accepted run", async ({
  page,
}) => {
  const email = process.env.DG_UI_TEST_EMAIL,
    password = process.env.DG_UI_TEST_PASSWORD;
  test.skip(
    !email || !password,
    "Requires an existing local DataGuard test account",
  );
  const keys: string[] = [];
  const runId = "00000000-0000-4000-8000-000000000004";
  await page.route("**/api/v1/datasets?*", (r) =>
    r.fulfill({ json: { items: [], limit: 50, offset: 0, has_more: false } }),
  );
  await page.route("**/api/v1/settings/connection-check", (r) =>
    r.fulfill({ json: { databricks: "connected" } }),
  );
  await page.route("**/api/v1/datasets", (route) => {
    keys.push(route.request().headers()["idempotency-key"]);
    return keys.length === 1
      ? route.fulfill({
          status: 503,
          json: {
            error: {
              code: "remote_unavailable",
              message: "Workspace unavailable",
            },
          },
        })
      : route.fulfill({ status: 202, json: { run_id: runId } });
  });
  await page.route("**/api/v1/runs/" + runId, (r) =>
    r.fulfill({
      json: {
        id: runId,
        dataset_id: "sample",
        version_id: "v1",
        status: "succeeded",
        created_at: "2025-01-01T00:00:00Z",
        tasks: [],
      },
    }),
  );
  await page.goto("/datasets");
  await page.getByLabel("Email", { exact: true }).fill(email!);
  await page.getByLabel("Password", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: "Check connection" }).click();
  await page.getByText("Register dataset", { exact: true }).click();
  await page.getByLabel("Dataset name").fill("Customer check");
  await page.getByLabel("Source file").setInputFiles({
    name: "customers.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("id\n1\n"),
  });
  await page.getByRole("button", { name: "Register and upload" }).click();
  await expect(page.getByRole("alert")).toContainText("Workspace unavailable");
  await page.getByRole("button", { name: "Check connection" }).click();
  await page.getByRole("button", { name: "Register and upload" }).click();
  await expect(
    page.getByRole("heading", { name: "Run details" }),
  ).toBeVisible();
  expect(keys).toHaveLength(2);
  expect(keys[0]).toBeTruthy();
  expect(keys[1]).toBe(keys[0]);
});
