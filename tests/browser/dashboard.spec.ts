import { test, expect } from "@playwright/test";
import { Pool } from "pg";
import { createHash } from "node:crypto";
import argon2 from "argon2";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
const pool = new Pool({ connectionString: process.env.TEST_DATABASE_URL });
const execFileAsync = promisify(execFile);
test.beforeAll(async () => {
  await pool.query('DELETE FROM "LoginLimit"');
  const passwordHash = await argon2.hash("Test-only-admin-password-123!");
  await pool.query(
    'INSERT INTO "User" ("id", "username", "passwordHash", "role") VALUES ($1, $2, $3, $4) ON CONFLICT ("username") DO UPDATE SET "passwordHash" = EXCLUDED."passwordHash", "role" = EXCLUDED."role"',
    ["test-admin-user", "admin", passwordHash, "ADMIN"],
  );
});
test.afterAll(async () => {
  await pool.query('DELETE FROM "User" WHERE "username" = $1', ["admin"]);
  await pool.end();
});
const credentials = {
  username: "test-clinic",
  password: "Test-only-password-123!",
};
async function login(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page.getByLabel("Login", { exact: true }).fill(credentials.username);
  await page.getByLabel("Hasło", { exact: true }).fill(credentials.password);
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Rozmowy pod kontrolą" }),
  ).toBeVisible();
}
test("protects data and rejects cross-origin login", async ({ request }) => {
  expect((await request.get("/api/dashboard")).status()).toBe(401);
  expect((await request.get("/api/notifications")).status()).toBe(401);
  expect((await request.get("/api/events")).status()).toBe(401);
  expect((await request.get("/api/calls/demo-0")).status()).toBe(401);
  expect(
    (
      await request.post("/api/auth/login", {
        data: credentials,
        headers: { origin: "https://untrusted.invalid" },
      })
    ).status(),
  ).toBe(403);
  expect(
    (await request.post("/api/webhooks/vapi", { data: {} })).status(),
  ).toBe(401);
});
test("clinic workflow, analytics, copy link and logout", async ({
  page,
  context,
}) => {
  const savedNote = `Notatka testowa ${Date.now()}`;
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await login(page);
  await expect(
    page.getByText("Tryb demonstracyjny", { exact: false }),
  ).toBeVisible();
  await page.screenshot({
    path: "test-results/overview-desktop.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "Kopiuj link do panelu" }).click();
  await expect
    .poll(() => page.evaluate(() => navigator.clipboard.readText()))
    .toBe("http://localhost:3111");
  const callbackNumber = await page.locator(".callback-item").first().locator("strong")
    .evaluate((element) => element.firstChild?.textContent?.trim() || "");
  await page.locator(".callback-item").first().click();
  const dialog = page.getByRole("dialog");
  await expect(
    dialog.getByRole("heading", { name: "Transkrypcja", exact: true }),
  ).toBeVisible();
  await dialog.getByLabel("Notatka dla zespołu").fill(savedNote);
  await dialog.getByRole("button", { name: "Zapisz zmiany" }).click();
  await expect(page.getByRole("status")).toContainText("Zmiany zapisane");
  await page.getByRole("button", { name: "Zamknij szczegóły" }).click();
  await page
    .getByRole("button", { name: "Połączenia", exact: false })
    .first()
    .click();
  await page
    .getByRole("textbox", { name: "Szukaj połączeń" })
    .fill(callbackNumber || "");
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await page
    .getByRole("button", { name: "Otwórz połączenie", exact: false })
    .click();
  await expect(page.getByLabel("Notatka dla zespołu")).toHaveValue(savedNote);
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Analityka", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Połączenia dzień po dniu" }),
  ).toBeVisible();
  await page.screenshot({
    path: "test-results/analytics-desktop.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "Ustawienia", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Dostęp do panelu" }),
  ).toBeVisible();
  await context.grantPermissions(["notifications"]);
  await page.getByRole("button", { name: "Włącz powiadomienia systemowe" }).click();
  await expect(page.getByRole("button", { name: "Wyłącz powiadomienia systemowe" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".notification-feedback")).toContainText("Powiadomienia włączone");
  await page.getByRole("button", { name: "Wyślij powiadomienie testowe" }).click();
  await expect(page.locator(".notification-feedback")).toContainText(/Wysłano powiadomienie testowe|nie mogła wyświetlić powiadomienia/);
  await expect(page).toHaveTitle("Tatravet · Panel połączeń");
  await page.getByRole("button", { name: "Wyloguj się" }).click();
  await expect(page).toHaveURL(/login/);
  expect(errors).toEqual([]);
});
test("mobile layout remains usable and contains table overflow", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page);
  await expect(page.locator(".stats-strip")).toBeVisible();
  await expect
    .poll(() =>
      page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    )
    .toBe(true);
  await page.screenshot({
    path: "test-results/overview-mobile.png",
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "Połączenia", exact: false })
    .first()
    .click();
  await page
    .getByRole("button", { name: "Otwórz połączenie", exact: false })
    .first()
    .click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.screenshot({
    path: "test-results/detail-mobile.png",
    fullPage: true,
  });
});
test("new call stays visible in the dashboard without browser permission", async ({ page }) => {
  let checks = 0;
  await page.route("**/api/events", (route) => route.fulfill({ status: 503, body: "" }));
  await page.route("**/api/notifications*", async (route) => {
    checks++;
    await route.fulfill({ json: {
      cursor: { at: checks === 1 ? "2026-11-15T10:00:00.000Z" : "2026-11-15T10:01:00.000Z", id: checks === 1 ? "initial" : "new-call" },
      newCount: checks === 1 ? 0 : 1,
      newCallbackCount: checks === 1 ? 0 : 1,
    } });
  });
  await login(page);
  await expect.poll(() => page.evaluate(() => localStorage.getItem("tatravet.notifications.cursor"))).toContain("initial");
  expect(checks).toBe(1);
  await expect(page.locator(".callback-alert")).toHaveCount(0);
  await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await expect(page.locator(".callback-alert")).toContainText("Nowe połączenie");
  await expect(page.locator(".callback-alert")).toContainText("Wymaga oddzwonienia.");
  await expect(page).toHaveTitle("(1) Tatravet · Panel połączeń");
  await page.locator(".callback-alert-action").click();
  await expect(page.locator(".callback-alert")).toHaveCount(0);
  await expect(page).toHaveTitle("Tatravet · Panel połączeń");
  await expect(page.getByRole("heading", { name: "Historia połączeń" })).toBeVisible();
});
test("invalid password does not authenticate", async ({ request }) => {
  const response = await request.post("/api/auth/login", {
    headers: { origin: "http://localhost:3111" },
    data: { ...credentials, password: "incorrect" },
  });
  expect(response.status()).toBe(401);
  expect((await request.get("/api/dashboard")).status()).toBe(401);
});

test("prevents lost note updates and expires sessions", async ({ request }) => {
  const auth = await request.post("/api/auth/login", {
    headers: { origin: "http://localhost:3111" },
    data: credentials,
  });
  expect(auth.ok()).toBe(true);
  const call = await (await request.get("/api/calls/demo-0")).json();
  const update = {
    followUp: "CALLBACK",
    note: call.note,
    revision: call.revision,
  };
  expect(
    (
      await request.patch("/api/calls/demo-0", {
        headers: { origin: "http://localhost:3111" },
        data: update,
      })
    ).status(),
  ).toBe(200);
  expect(
    (
      await request.patch("/api/calls/demo-0", {
        headers: { origin: "http://localhost:3111" },
        data: update,
      })
    ).status(),
  ).toBe(409);
  const token = (await request.storageState()).cookies.find(
    (c) => c.name === "tatravet_session",
  );
  expect(token?.secure).toBe(true);
  expect(token?.httpOnly).toBe(true);
  expect(token?.sameSite).toBe("Lax");
  const hash = createHash("sha256").update(token!.value).digest("hex");
  await pool.query('UPDATE "Session" SET "expiresAt"=$2 WHERE "tokenHash"=$1', [
    hash,
    new Date(Date.now() - 60000).toISOString(),
  ]);
  expect((await request.get("/api/dashboard")).status()).toBe(401);
});

test("urgent callback status is red in call history and its own chart category", async ({ page }) => {
  await login(page);
  await page.getByRole("button", { name: "Połączenia", exact: false }).first().click();
  await page.getByRole("textbox", { name: "Szukaj połączeń" }).fill("000 000 001");
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await page.getByRole("button", { name: "Otwórz połączenie", exact: false }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Status sprawy").selectOption("CALLBACK_URGENT");
  await dialog.getByRole("button", { name: "Zapisz zmiany" }).click();
  await expect(dialog.locator(".badge.callback_urgent")).toContainText("Pilne");
  await page.getByRole("button", { name: "Zamknij szczegóły" }).click();
  await expect(page.locator("tbody tr .badge.callback_urgent")).toContainText("Do oddzwonienia - Pilne");
  await page.getByRole("button", { name: "Analityka", exact: true }).click();
  const urgent = page.locator(".reason-legend li").filter({ hasText: "Do oddzwonienia - Pilne" });
  await expect(urgent).toBeVisible();
  await expect(urgent.locator(".reason-swatch")).toHaveCSS("background-color", "rgb(201, 53, 53)");
});
test("admin signs in but cannot change its password in Settings or through the API", async ({ page, request }) => {
  await page.goto("/login");
  await page.getByLabel("Login", { exact: true }).fill("admin");
  await page.getByLabel("Hasło", { exact: true }).fill("Test-only-admin-password-123!");
  await page.getByRole("button", { name: "Zaloguj się", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Rozmowy pod kontrolą" })).toBeVisible();
  await expect(page.locator(".sidebar-bottom .admin-account")).toContainText("Administrator");
  await expect(page.locator(".sidebar-bottom .admin-account")).toContainText("Konto: admin");
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator(".mobile-admin-account")).toBeVisible();
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.getByRole("button", { name: "Ustawienia", exact: true }).click();
  await expect(page.getByText("Login administratora:")).toBeVisible();
  await expect(page.getByText("Hasło administratora można zmienić tylko w Railway.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Zmień hasło" })).toHaveCount(0);
  const session = await page.context().request;
  expect((await session.post("/api/auth/password", {
    headers: { origin: "http://localhost:3111" },
    data: { current: "Test-only-admin-password-123!", password: "Another-test-admin-password-123!" },
  })).status()).toBe(403);
  expect((await request.post("/api/auth/login", {
    headers: { origin: "http://localhost:3111" },
    data: { username: "admin", password: "Another-test-admin-password-123!" },
  })).status()).toBe(401);
});

test("clinic password change revokes clinic sessions but keeps admin signed in", async ({
  request,
  playwright,
}) => {
  const second = await playwright.request.newContext({
    baseURL: "http://localhost:3111",
  });
  const options = {
    headers: { origin: "http://localhost:3111" },
    data: credentials,
  };
  await request.post("/api/auth/login", options);
  await second.post("/api/auth/login", options);
  const adminSession = await playwright.request.newContext({ baseURL: "http://localhost:3111" });
  expect((await adminSession.post("/api/auth/login", {
    headers: options.headers,
    data: { username: "admin", password: "Test-only-admin-password-123!" },
  })).status()).toBe(200);
  const temporary = "Temporary-test-password-987!";
  expect(
    (
      await request.post("/api/auth/password", {
        headers: options.headers,
        data: { current: credentials.password, password: temporary },
      })
    ).status(),
  ).toBe(200);
  expect((await request.get("/api/dashboard")).status()).toBe(401);
  expect((await second.get("/api/dashboard")).status()).toBe(401);
  expect((await adminSession.get("/api/dashboard")).status()).toBe(200);
  await request.post("/api/auth/login", {
    headers: options.headers,
    data: { ...credentials, password: temporary },
  });
  expect(
    (
      await request.post("/api/auth/password", {
        headers: options.headers,
        data: { current: temporary, password: credentials.password },
      })
    ).status(),
  ).toBe(200);
  await second.dispose();
  await adminSession.dispose();
});

test("Railway admin reset revokes only administrator sessions", async ({ playwright }) => {
  await pool.query('DELETE FROM "LoginLimit"');
  const clinic = await playwright.request.newContext({ baseURL: "http://localhost:3111" });
  const admin = await playwright.request.newContext({ baseURL: "http://localhost:3111" });
  const headers = { origin: "http://localhost:3111" };
  try {
    expect((await clinic.post("/api/auth/login", { headers, data: credentials })).status()).toBe(200);
    expect((await admin.post("/api/auth/login", { headers, data: {
      username: "admin", password: "Test-only-admin-password-123!",
    } })).status()).toBe(200);
    await execFileAsync("npm", ["run", "account:admin"], { env: {
      ...process.env,
      DATABASE_URL: process.env.TEST_DATABASE_URL,
      ADMIN_PASSWORD: "Rotated-test-admin-password-123!",
    } });
    expect((await admin.get("/api/dashboard")).status()).toBe(401);
    expect((await clinic.get("/api/dashboard")).status()).toBe(200);
    expect((await admin.post("/api/auth/login", { headers, data: {
      username: "admin", password: "Test-only-admin-password-123!",
    } })).status()).toBe(401);
    expect((await admin.post("/api/auth/login", { headers, data: {
      username: "admin", password: "Rotated-test-admin-password-123!",
    } })).status()).toBe(200);
  } finally {
    await execFileAsync("npm", ["run", "account:admin"], { env: {
      ...process.env,
      DATABASE_URL: process.env.TEST_DATABASE_URL,
      ADMIN_PASSWORD: "Test-only-admin-password-123!",
    } });
    await clinic.dispose();
    await admin.dispose();
  }
});

test("clinic recovery command leaves the administrator password valid", async ({ playwright }) => {
  const admin = await playwright.request.newContext({ baseURL: "http://localhost:3111" });
  const headers = { origin: "http://localhost:3111" };
  try {
    expect((await admin.post("/api/auth/login", { headers, data: {
      username: "admin", password: "Test-only-admin-password-123!",
    } })).status()).toBe(200);
    await execFileAsync("npm", ["run", "account"], { env: {
      ...process.env,
      DATABASE_URL: process.env.TEST_DATABASE_URL,
      CLINIC_USERNAME: credentials.username,
      CLINIC_PASSWORD: "Rotated-test-clinic-password-123!",
    } });
    expect((await admin.get("/api/dashboard")).status()).toBe(200);
  } finally {
    await execFileAsync("npm", ["run", "account"], { env: {
      ...process.env,
      DATABASE_URL: process.env.TEST_DATABASE_URL,
      CLINIC_USERNAME: credentials.username,
      CLINIC_PASSWORD: credentials.password,
    } });
    await admin.dispose();
  }
});
