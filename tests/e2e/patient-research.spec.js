// Patient Research Observatory: its data changes every week without a person
// looking, so the page is checked for shape and never for exact counts.
import { expect, test } from "@playwright/test";

const count = async (page) => Number((await page.locator("#n").textContent()).replace(/\D/g, ""));

test("papers load, filter, open and export", async ({ page }) => {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/tools/patient-research.html#papers");
  await expect(page.locator("#status")).toContainText("Updated");
  const all = await count(page);
  expect(all).toBeGreaterThan(5000);

  await page.locator("#clin").check();
  const clinicians = await count(page);
  expect(clinicians).toBeGreaterThan(5);
  expect(clinicians).toBeLessThan(all);

  await page.locator("#pb .t").first().click();
  await expect(page.locator("tr.more a").first()).toHaveAttribute("href", /pubmed\.ncbi\.nlm\.nih\.gov\/\d+/);

  const [file] = await Promise.all([page.waitForEvent("download"), page.locator("#csv").click()]);
  expect(file.suggestedFilename()).toBe("patient-research-observatory.csv");
  const { readFileSync } = await import("node:fs");
  const lines = readFileSync(await file.path(), "utf8").trim().split("\r\n");
  expect(lines.length).toBe(clinicians + 1);
  expect(errors).toEqual([]);
});

test("each tab opens from its own link and nothing scrolls sideways", async ({ page }) => {
  for (const tab of ["home", "papers", "updates", "lists", "projects", "involved", "about", "methods"]) {
    await page.goto(`/tools/patient-research.html?${tab}#${tab}`);
    await expect(page.locator(`#s-${tab}`)).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
  }
  // Old links to the removed Patient posts tab land on the front page
  await page.goto("/tools/patient-research.html?p#posts");
  await expect(page.locator("#s-home")).toBeVisible();
  await expect(page.locator("h1")).toHaveText("Patient Research Observatory");
});

test("free to read keeps papers with an open copy, and an author statement shows its source", async ({ page }) => {
  await page.goto("/tools/patient-research.html#papers");
  await expect(page.locator("#status")).toContainText("Updated");
  const all = await count(page);
  await page.locator("#free").check();
  const free = await count(page);
  expect(free).toBeGreaterThan(all / 4);
  expect(free).toBeLessThan(all);
  await page.selectOption("#ev", "said");
  expect(await count(page)).toBeGreaterThan(200);
  await page.locator("#pb .t").first().click();
  await expect(page.locator("tr.more")).toContainText("statement");
  await expect(page.locator('tr.more a[href*="pmc.ncbi.nlm.nih.gov/articles/PMC"]')).toHaveText("Read it free");
});

test("the Live sign goes away when updates stop arriving", async ({ page }) => {
  const serve = (days) =>
    page.route("**/patient-research/papers.json", async (route) => {
      const res = await route.fetch();
      const data = await res.json();
      data.about.updated = new Date(Date.now() - days * 864e5).toISOString().slice(0, 10);
      await route.fulfill({ response: res, json: data });
    });
  await serve(2);
  await page.goto("/tools/patient-research.html#papers");
  await expect(page.locator("#live")).toBeVisible();
  // The dot has to flash, including for visitors who ask for reduced motion.
  for (const reducedMotion of ["no-preference", "reduce"]) {
    await page.emulateMedia({ reducedMotion });
    const opacity = () => page.locator("#live i").evaluate((e) => Number(getComputedStyle(e).opacity));
    await expect.poll(opacity, { intervals: [60] }).toBeGreaterThan(0.9);
    await expect.poll(opacity, { intervals: [60] }).toBeLessThan(0.2);
  }
  await page.unrouteAll();
  await serve(20);
  await page.reload();
  await expect(page.locator("#status")).toContainText("days ago");
  await expect(page.locator("#live")).toBeHidden();
});

test("suggestions become a ready-written message", async ({ page }) => {
  await page.goto("/tools/patient-research.html#run");
  await expect(page.locator("#d-run")).toBeVisible();
  await expect(page.locator("#d-join")).toBeHidden();
  expect(await page.evaluate(() => scrollY)).toBe(0);
  await page.locator("#d-run .sugg").click();
  await expect(page.locator("#sk")).toHaveValue("Ongoing patient-led project");
  await page.fill("#su", "https://example.org/a?b=1&c=2");
  await page.fill("#sw", "Run by patients & carers");
  const mail = await page.locator("#sm").getAttribute("href");
  expect(mail).toMatch(/^mailto:[^?]+@[^?]+\?subject=/);
  expect(decodeURIComponent(mail)).toContain("https://example.org/a?b=1&c=2\nWhy: Run by patients & carers");
  expect(new URL(await page.locator("#sg").getAttribute("href")).searchParams.get("body")).toContain("patients & carers");
});

test("alerts carry the visitor's keywords and topic to PubMed", async ({ page, request }) => {
  test.setTimeout(45_000); // opens all 19 feeds
  await page.goto("/tools/patient-research.html#papers");
  await expect(page.locator("#status")).toContainText("Updated");
  await page.fill("#q", "fatigue");
  await page.selectOption("#topic", "Long COVID");
  await page.click("#alert");
  await expect(page.locator("#ad")).toBeVisible(); // opens once the search phrases have loaded
  const url = new URL(await page.locator("#ap").getAttribute("href"));
  expect(url.hostname).toBe("pubmed.ncbi.nlm.nih.gov");
  const term = url.searchParams.get("term");
  expect(term).toContain("(fatigue) AND (");
  expect(term).toContain('"long covid"[tw]');
  expect(term).toContain('"patient author"[ad]');
  for (const t of await page.locator("#at option").evaluateAll((o) => o.map((x) => x.value))) {
    await page.selectOption("#at", t);
    const feed = await request.get("/tools/" + (await page.locator("#af").getAttribute("href")));
    expect(feed.ok(), t).toBe(true);
    expect(await feed.text()).toContain("<item>");
    const mail = new URL(await page.locator("#ae").getAttribute("href"));
    expect(mail.hostname).toBe("feedrabbit.com");
    expect(mail.searchParams.get("url")).toBe(await page.locator("#af").evaluate((a) => a.href)); // a full address, since Feedrabbit has to fetch it
    await expect(page.locator("#ae")).toHaveText(`Get ${t || "all new"} papers by email`);
  }
});

test("ongoing projects filter by need and warn when a source page changed", async ({ page }) => {
  await page.route("**/patient-research/projects.json", async (route) => {
    const res = await route.fetch();
    const data = await res.json();
    data[0].moved = "2027-01-04";
    await route.fulfill({ response: res, json: data });
  });
  await page.goto("/tools/patient-research.html#projects");
  const items = page.locator("#jl > li");
  await expect(items.first()).toBeVisible();
  const all = await items.count();
  expect(all).toBeGreaterThan(20);
  await expect(page.locator("#jl mark")).toHaveCount(1);
  await page.locator("#jn").selectOption("join");
  const joinable = await items.count();
  expect(joinable).toBeGreaterThan(3);
  expect(joinable).toBeLessThan(all);
  await expect(page.locator("#jc")).toHaveText(`${joinable} projects`);
});

test("the study map and its list always show the same studies", async ({ page }) => {
  await page.goto("/tools/patient-research.html#involved");
  const count = async () => parseInt((await page.locator("#fk").textContent()).replace(",", ""), 10);
  // Every study in the list has a link; "Show more" is pressed until the list is complete
  const listed = async () => {
    while (await page.locator("#fm").isVisible()) await page.locator("#fm").click();
    return page.locator("#fl h3 a").count();
  };
  await expect(page.locator("#fl h3").first()).toBeVisible();
  const all = await count();
  expect(all).toBeGreaterThan(300);
  await expect(page.locator("#fs")).toBeHidden();

  await page.locator("#fc").selectOption("United States");
  await page.locator("#fs").selectOption("Florida");
  const florida = await count();
  expect(florida).toBeGreaterThan(5);
  expect(florida).toBeLessThan(all);
  expect(await listed()).toBe(florida);
  for (const w of await page.locator("#fl dl").evaluateAll((d) => d.map((x) => x.textContent))) expect(w).toContain("Florida");

  // Zoom until a circle is one city; its number must match the list
  await page.locator('#fw [data-k="s"]').click();
  for (let i = 0; i < 8 && !(await page.locator("#fp").isVisible()); i++) await page.locator("#mg .m").first().click();
  await expect(page.locator("#fp")).toBeVisible();
  const n = await page.locator("#mg .m.sel").getAttribute("data-n");
  expect(await count()).toBe(Number(n));
  await page.locator("#fp").click();
  expect(await count()).toBe(florida);

  await page.locator("#fx").click();
  expect(await count()).toBe(all);
  await page.locator("#fo").check();
  const online = await listed();
  expect(online).toBe(await count());
  await expect(page.locator("#fl mark")).toHaveCount(online);
  await page.locator("#fq").fill("zzzz");
  await expect(page.locator("#fl")).toContainText("No open studies match");
});

test("university study pages show on the map, by state and on their own", async ({ page }) => {
  await page.goto("/tools/patient-research.html#involved");
  await expect(page.locator("#ul h3").first()).toBeVisible();
  const count = async () => parseInt(await page.locator("#uk").textContent(), 10);
  expect(await count()).toBeGreaterThan(100);
  await page.locator('#fw [data-k="u"]').click();
  await expect(page.locator("#fa")).toBeHidden();
  await page.locator("#fc").selectOption("United States");
  await page.locator("#fs").selectOption("Florida");
  await expect(page.locator("#ul")).toContainText("University of Central Florida");
  const florida = await count();
  while (await page.locator("#um").isVisible()) await page.locator("#um").click();
  expect(await page.locator("#ul h3 a").count()).toBe(florida);
  for (const w of await page.locator("#ul dl").allTextContents()) expect(w).toContain("Florida");
  const shown = await page.locator("#mg .m").evaluateAll((m) => m.reduce((n, g) => n + Number(g.dataset.u), 0));
  expect(shown).toBe(florida);
  // These pages have no "online only" field, so the filter hides them and says why
  await page.locator("#fo").check();
  await expect(page.locator("#uk")).toContainText("hidden");
  await expect(page.locator("#ul h3")).toHaveCount(0);
});

test("near me sorts by distance and sends the location nowhere", async ({ page, context }) => {
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation({ latitude: 28.602, longitude: -81.2 });
  await page.goto("/tools/patient-research.html#involved");
  await expect(page.locator("#fl h3").first()).toBeVisible();
  const sent = [];
  page.on("request", (r) => sent.push(r.url()));
  await page.locator("#fn").click();
  await expect(page.locator("#fk")).toContainText("within 100 miles");
  const miles = (await page.locator("#fl dl").allTextContents()).map((t) => Number(t.match(/\((\d+) miles\)/)[1]));
  expect(miles.length).toBeGreaterThan(1);
  expect(miles).toEqual([...miles].sort((a, b) => a - b));
  expect(sent).toEqual([]);
});

test("the map zooms with a pinch and keeps the spot between the fingers still", async ({ page }) => {
  await page.goto("/tools/patient-research.html#involved");
  await expect(page.locator("#fk")).toContainText("open stud");
  await page.locator("#map").scrollIntoViewIfNeeded();
  const run = (steps) =>
    page.evaluate((steps) => {
      const svg = document.querySelector("#mv"), b = svg.getBoundingClientRect(), cx = b.left + b.width / 2, cy = b.top + b.height / 2;
      const spot = () => { const v = svg.viewBox.baseVal; return [v.x + v.width / 2, v.y + v.height / 2, v.width]; };
      const send = (type, id, dx) => svg.dispatchEvent(new PointerEvent(type, { pointerId: id, pointerType: "touch", clientX: cx + dx, clientY: cy, bubbles: true }));
      const before = spot();
      send("pointerdown", 1, -steps[0]); send("pointerdown", 2, steps[0]);
      for (const d of steps.slice(1)) { send("pointermove", 1, -d); send("pointermove", 2, d); }
      send("pointerup", 1, 0); send("pointerup", 2, 0);
      return { before, after: spot() };
    }, steps);
  const closer = await run([30, 45, 60, 90]);
  expect(closer.after[2]).toBeCloseTo(closer.before[2] / 3, 0);
  expect(Math.abs(closer.after[0] - closer.before[0])).toBeLessThan(2);
  const back = await run([90, 60, 30]);
  expect(back.after[2]).toBeCloseTo(closer.before[2], 0);
  // trackpad pinch
  const w = await page.evaluate(() => {
    const svg = document.querySelector("#mv"), b = svg.getBoundingClientRect(), a = svg.viewBox.baseVal.width;
    const go = (ctrlKey) => { const e = new WheelEvent("wheel", { deltaY: -50, ctrlKey, clientX: b.left + 90, clientY: b.top + 90, bubbles: true, cancelable: true }); svg.dispatchEvent(e); return [e.defaultPrevented, svg.viewBox.baseVal.width]; };
    return { a, plain: go(false), pinch: go(true) };
  });
  expect(w.plain).toEqual([false, w.a]); // ordinary scrolling still moves the page
  expect(w.pinch[0]).toBe(true);
  expect(w.pinch[1]).toBeLessThan(w.a);
});

const front = async (page, hash = "") => {
  await page.goto("about:blank");
  await page.goto(`/tools/patient-research.html${hash}`);
  await expect(page.locator("#hwl > div")).toHaveCount(6);
};

test("the front page leads to papers, a condition and the watch lists", async ({ page }) => {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await front(page);
  await expect(page.locator("#s-home")).toBeVisible();
  // a chart row opens exactly the papers it counted
  await expect(page.locator("#hcl a")).toHaveCount(8);
  await page.locator("#hcm").click();
  expect(await page.locator("#hcl a").count()).toBeGreaterThan(12);
  const row = page.locator('#hcl a[data-topic="Kidney"]');
  const shown = (await row.locator(".bar2").first().textContent()).replace(/\D/g, "");
  await row.click();
  await expect(page.locator("#s-papers")).toBeVisible();
  expect(await count(page)).toBe(Number(shown));
  // patient-led button
  await front(page);
  await page.locator(".trio a[data-first]").click();
  await expect(page.locator("#first")).toBeChecked();
  expect(await count(page)).toBeLessThan(2000);
  // a word search, then a condition that has its own page, then nothing found (and no markup from the visitor)
  for (const [word, ok] of [["asthma", /#condition\/asthma$/], ["Cystic Fibrosis", /#lists\/rare\/cystic-fibrosis$/], ["<img src=x>", /#condition/]]) {
    await front(page);
    await page.fill("#ci", word);
    await page.locator("#cf button").click();
    await expect(page).toHaveURL(ok);
    if (word[0] == "<") {
      await expect(page.locator("#lv")).toContainText("Nothing on this site names it yet");
      await expect(page.locator("#lv img")).toHaveCount(0);
    } else expect(await page.locator("#lpl li h3").count()).toBeGreaterThan(3);
  }
  expect(errors).toEqual([]);
});

test("all six watch lists open, count what they show and narrow to patient-led", async ({ page }) => {
  for (const id of ["rare", "post-infection", "womens-health", "alone", "major-journals", "clinicians"]) {
    await front(page, `#lists/${id}`);
    const n = Number((await page.locator("#lpk").textContent()).replace(/\D/g, ""));
    expect(n).toBeGreaterThan(10);
    expect(await page.locator("#lpl li").count()).toBe(Math.min(20, n));
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
  }
  await front(page, "#lists/rare");
  await page.fill("#lq", "hemoph");
  await expect(page.locator("#lsub li").filter({ hasText: /hemoph/i }).first()).toBeVisible();
  expect(await page.locator("#lsub li").count()).toBeLessThan(6);
  await page.locator("#lsub a", { hasText: /^Hemophilia$/ }).click();
  await expect(page.locator("#lv h2.t1")).toHaveText("Hemophilia");
  await front(page, "#lists/rare");
  await page.locator("#lled").check();
  await expect(page.locator("#lpk")).toContainText("led by patients");
  expect(await page.locator("#lpl li", { hasText: "Patient-led" }).count()).toBe(20);
  await page.locator("#lpm").click();
  await expect(page.locator("#lpl li")).toHaveCount(40);
});

test("updates from every source read the same way and can be narrowed", async ({ page }) => {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await front(page, "#updates");
  expect(await page.evaluate(() => { const i = [...document.querySelectorAll("[id]")].map((e) => e.id); return i.filter((x, n) => i.indexOf(x) != n); })).toEqual([]);
  const num = async (l) => Number((await l.textContent()).replace(/\D/g, ""));
  const all = await num(page.locator('#fuk [data-k=""] .num'));
  let sum = 0;
  for (const k of ["news", "grant", "study", "company", "gov"]) {
    await page.locator(`#fuk [data-k="${k}"]`).click();
    await expect(page).toHaveURL(new RegExp(`#updates/${k}$`));
    const n = await num(page.locator(`#fuk [data-k="${k}"] .num`));
    expect(n).toBeGreaterThan(0);
    sum += n;
    await expect(page.locator("#fun")).toContainText(`${n} update`);
    expect(await page.locator("#fup li").count()).toBe(Math.min(20, n));
    await expect(page.locator("#fux")).not.toBeEmpty();
    for (const h of await page.locator("#fup li h3 a").evaluateAll((a) => a.map((x) => x.href))) expect(h).toMatch(/^https:/);
    const words = (await page.locator("#fup").innerText());
    expect(words).not.toMatch(/undefined|null|NaN|\.\./);
    if (k == "grant") for (const li of await page.locator("#fup li").all()) await expect(li.locator("mark")).toHaveCount(1);
    if (k == "company") for (const li of await page.locator("#fup li").all()) expect(await li.innerText()).toMatch(/Compan(y|ies) involved|a company\./);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
  }
  expect(sum).toBe(all);
  await page.locator('#fuk [data-k=""]').click();
  await page.locator("#fum").click();
  await expect(page.locator("#fup > li")).toHaveCount(40);
  await page.fill("#fuq", "cystic fibrosis");
  expect(await page.locator("#fup > li").count()).toBeGreaterThan(0);
  await page.fill("#fuq", "<img src=x>");
  await expect(page.locator("#fup")).toContainText("No updates match");
  await front(page, "#news");
  await expect(page.locator("#s-updates")).toBeVisible();
  // countries
  await front(page);
  await expect(page.locator("#hgl .rw")).toHaveCount(8);
  await page.locator("#hgm").click();
  expect(await page.locator("#hgl .rw").count()).toBeGreaterThan(30);
  expect(errors).toEqual([]);
});
