const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");
const fs = require("node:fs"),
  path = require("node:path"),
  url = require("node:url");
const root = path.join(__dirname, "..");
const queue = fs
  .readFileSync(path.join(root, "results/review_queue.csv"), "utf8")
  .split("\n");
async function test() {
  const b = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const p = await b.newPage({
      viewport: { width: 1420, height: 940 },
      acceptDownloads: true,
    });
    const log = [],
      errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("request", (r) => {
      if (/^https?:/.test(r.url())) errors.push(r.url());
    });
    p.setDefaultTimeout(12000);
    await p.goto(
      url.pathToFileURL(path.join(root, "dashboard/index.html")).href,
    );
    const click = (selector) => p.locator(selector).first().click();
    const read = (selector) => p.locator(selector).first().innerText();
    const check = (ok, title) => {
      assert.ok(ok, title);
      log.push(title);
    };
    await p.waitForSelector("#summary .stat");
    check((await p.locator("#summary .stat").count()) === 5, "Five executive KPI cards");
    for (const [j, n, visits, days] of [
      [0, "468,421", "70,263", 64],
      [1, "86,488", "12,964", 21],
      [2, "93,610", "14,041", 64],
    ]) {
      await p.selectOption("#scope", String(j));
      const c = await read("#summary");
      check(
        c.includes(n) && c.includes(visits),
        "Population and visits, view " + j,
      );
      check(
        (await p.locator(".dot").count()) === days,
        "Daily points, view " + j,
      );
      await click("[data-measure=loss]");
      check(
        (await read("#chartlabel")).includes("yield"),
        "Loss toggle, view " + j,
      );
      const target = p.locator(".dot").nth(2);
      await target.hover();
      check(await p.locator(".tip").isVisible(), "Trend tooltip, view " + j);
      const day = await target.getAttribute("data-day");
      await target.click();
      check(
        (await p.inputValue("#day")) === day,
        "Chart to day filter, view " + j,
      );
      await click("nav [data-tab=overview]");
      await click("[data-measure=risk]");
      for (const g of ["Drier", "Greener", "Unassigned"]) {
        await p.locator(".group").filter({ hasText: g }).click();
        check(
          (await read("#records tbody tr")).includes(g),
          "Group filter " + g + ", view " + j,
        );
        await click("[data-tab=overview]");
      }
      await click("#why");
      const evText = await read("#tests");
      check(
        evText.includes("Coverage floor") &&
          evText.includes("HGB-D") &&
          evText.includes("PASS") &&
          evText.includes("Valid 8x8 patch present"),
        "Costs, 7 models, visual slices & prompt-injection, view " + j,
      );
      await click("[data-dim=farm_id]");
      check((await read("#tests")).includes("G01"), "Subgroup explorer farm_id, view " + j);
      await click("[data-fmod=HGB-D]");
      check((await read("#tests")).includes("Sensor+Patch"), "Failure model toggle HGB-D, view " + j);
      await click("[data-tab=overview]");
      await click("#all");
      check(
        (await read("#found")).includes(visits),
        "Queue headline, view " + j,
      );
      const line = await read("#records tbody tr");
      await click("#next");
      check((await read("#records tbody tr")) !== line, "Next page, view " + j);
      await click("#prev");
      check(
        (await read("#records tbody tr")) === line,
        "Previous page, view " + j,
      );
      await click("#records button");
      const det = await read("#details");
      check(
        det.includes("Expected loss") || det.includes("EXPECTED LOSS"),
        "Details, view " + j,
      );
      check(
        (await p.locator(".impact").count()) === 5 &&
          det.includes("97.5%") &&
          det.includes("Conditional 90%") &&
          (await p.locator(".spark-svg").count()) === 2 &&
          (await p.locator(".patchbox").isVisible()),
        "Explanations, CQR bounds, sparklines & patch box, view " + j,
      );
      await click("#close");
      await click("[data-set=all]");
      check((await read("#found")).includes(n), "All eligible, view " + j);
      for (const field of ["farm", "group", "crop", "state", "day"]) {
        await p.selectOption("#" + field, { index: 1 });
        const label = await p
          .locator("#" + field + " option:checked")
          .innerText();
        check(
          (await read("#records tbody tr")).includes(label),
          "Single " + field + " filter, view " + j,
        );
        await p.selectOption("#" + field, "");
      }
      for (const [sort, k] of [
        ["loss", 7],
        ["risk", 6],
      ]) {
        await p.selectOption("#sort", sort);
        const values = (
          await p
            .locator("#records tbody tr td:nth-child(" + (k + 1) + ")")
            .allInnerTexts()
        ).map(parseFloat);
        check(
          values.length === 12 &&
            values.every((v, i) => !i || v <= values[i - 1]),
          sort + " order, view " + j,
        );
      }
      await p.selectOption("#sort", "recent");
      check(
        (await read("#records tbody tr")).includes("5 Mar"),
        "Date order, view " + j,
      );
      await p.fill("#search", "no matches");
      check(
        (await p.locator("#download").isDisabled()) &&
          (await p.locator(".empty").isVisible()),
        "No results, view " + j,
      );
      await click("#clear");
      check(
        (await read("#found")).includes(visits) &&
          (await p.inputValue("#sort")) === "priority",
        "Clear filters, view " + j,
      );
      await click("nav [data-tab=overview]");
    }
    await click("nav [data-tab=trust]");
    const trustText = await read("#trustbody");
    check(
      trustText.includes("500,000") &&
        trustText.includes("468,421") &&
        trustText.includes("conflicting repeat") &&
        trustText.includes("Unverified farm"),
      "Trusted evidence tab",
    );
    await click("nav [data-tab=brief]");
    const briefText = await read("#briefbody");
    check(
      briefText.includes("Defer live field dispatch") &&
        briefText.includes("Pre-pilot verification gates") &&
        briefText.includes("limitations"),
      "Sponsor brief tab",
    );
    await click("nav [data-tab=overview]");
    await p.selectOption("#scope", "0");
    const id = queue[1].split(",")[1],
      plot = queue[1].split(",")[2];
    await click("#top button");
    check(
      (await read("#recordname")).includes(id),
      "Top record agrees with exported queue",
    );
    await p.keyboard.press("Escape");
    const queuedPatchId = await p.evaluate(() => {
      const firstIdx = patchMap.keys().next().value;
      return firstIdx === undefined ? null : code("record_id", firstIdx);
    });
    assert.ok(queuedPatchId, "At least one queued record has 8x8 patch pixels");
    await click("#all");
    await p.fill("#search", queuedPatchId);
    await click("#records button");
    check(
      (await p.locator(".patch-svg rect").count()) === 64,
      "Synthetic 8x8 patch SVG renders 64 pixels",
    );
    await click("#close");
    await p.fill("#search", plot.toLowerCase());
    check(
      (await read("#records tbody tr")).includes(plot),
      "Case-insensitive plot search",
    );
    await p.fill("#search", id);
    check(
      (await p.locator("#records tbody tr").count()) === 1,
      "Exact record search",
    );
    const [download] = await Promise.all([
      p.waitForEvent("download"),
      click("#download"),
    ]);
    const lines = fs
      .readFileSync(await download.path(), "utf8")
      .trim()
      .split(/\r?\n/);
    check(
      lines.length === 2 && lines[1].startsWith(id + "," + plot + ","),
      "Filtered CSV contents",
    );
    await click("#clear");
    const [full] = await Promise.all([
      p.waitForEvent("download"),
      click("#download"),
    ]);
    const records = fs
      .readFileSync(await full.path(), "utf8")
      .trim()
      .split(/\r?\n/);
    check(
      records.length === 70264 &&
        records
          .slice(1)
          .every(
            (line, i) => line.split(",")[0] === queue[i + 1].split(",")[1],
          ),
      "All queue export IDs and ranks",
    );
    await click("nav [data-tab=overview]");
    await p.locator(".dot").first().focus();
    await p.keyboard.press("Enter");
    check((await p.inputValue("#day")) === "0", "Keyboard trend drill-down");
    for (const width of [390, 768, 1280]) {
      await p.setViewportSize({ width, height: 850 });
      for (const tab of ["overview", "queue", "trust", "evidence", "brief"]) {
        await click("[data-tab=" + tab + "]");
        await p.waitForTimeout(130);
        check(
          await p.evaluate(() => document.body.scrollWidth <= innerWidth + 1),
          "Layout " + tab + " at " + width + "px",
        );
      }
    }
    check(errors.length === 0, "No page errors or HTTP requests");
    console.log(
      JSON.stringify(
        { browser: "Chrome " + b.version(), passed: log.length, checks: log },
        null,
        2,
      ),
    );
  } finally {
    await b.close();
  }
}
test().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
