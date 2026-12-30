import { test, expect } from "@playwright/test";
for (const width of [390, 1366]) {
  test(
    "AI-7 research, chart and private history at " + width,
    async ({ page, context }) => {
      await context.grantPermissions(["clipboard-read", "clipboard-write"]);
      await page.setViewportSize({ width, height: 840 });
      const errors = [];
      page.on("pageerror", (e) => errors.push(e.message));
      let sent = 0,
        turn,
        stored = false;
      await page.route("**/api/ai-7/**", async (route) => {
        const req = route.request(),
          path = new URL(req.url()).pathname.slice("/api/ai-7".length);
        if (path === "/readiness")
          return route.fulfill({
            json: { configured: true, management: true, radar: true },
          });
        if (path === "/chat") {
          sent++;
          turn = {
            ...req.postDataJSON(),
            title: "North coast intake",
            language: "English",
            coverage: "complete",
            verification: "reviewed",
            blocks: [
              {
                text: "Reports fell by **50%** from January to March.",
                refs: ["W1"],
              },
              {
                text: "| Month | Reports |\n|---|---:|\n| January | 120 |\n| February | 90 |\n| March | 60 |",
                refs: ["W1", "W1"],
              },
            ],
            sources: [
              {
                id: "W1",
                url: "https://example.org/registry",
                title: "Intake register",
                group: "web",
                excerpt: "January 120, February 90, March 60.",
              },
            ],
            series: [
              {
                metric: "Monthly receipts",
                population: "North",
                period: "Q1",
                unit: "reports",
                kind: "line",
                points: ["January", "February", "March"].map((label, i) => ({
                  label,
                  value: 120 - i * 30,
                  source: "W1",
                })),
              },
            ],
            trail: [],
            show_visual: true,
            suggestions: ["What can we conclude?"],
          };
          return route.fulfill({
            json: { turn, saved: false, reason: "full" },
          });
        }
        if (path.endsWith("/retry")) {
          stored = true;
          return route.fulfill({ json: { turn, saved: true } });
        }
        if (path === "/history")
          return route.fulfill({ json: stored ? [turn] : [] });
        return route.fulfill({ json: { turns: [turn], files: [] } });
      });
      await page.goto("/e2e/ai7-fixture.html");
      const q = page.getByLabel("Message AI-7");
      await expect(q).toBeVisible();
      await page.screenshot({
        path: "ai7-test-results/empty-" + width + ".png",
      });
      await q.fill("How did reports change?");
      await q.dispatchEvent("keydown", {
        key: "Enter",
        isComposing: true,
        bubbles: true,
      });
      await q.press("Shift+Enter");
      expect(await q.inputValue()).toContain("\n");
      await q.press("Enter");
      await expect(page.getByText("50%", { exact: true })).toBeVisible();
      await expect(page.locator(".recharts-line-curve")).toBeVisible();
      await expect(page.locator(".a7body table tbody tr")).toHaveCount(3);
      await expect(page.locator(".a7body table th").last()).toHaveText(
        "Reports",
      );
      await expect(page.locator(".a7body a.a7cite")).toHaveCount(2);
      await expect(page.locator(".a7body a.a7cite").last()).toContainText(
        "[1]",
      );
      await page.getByRole("button", { name: "Copy", exact: true }).click();
      expect(
        await page.evaluate(() => navigator.clipboard.readText()),
      ).toContain("February");
      await page.getByText("Retry save").click();
      await expect(page.getByText("Saved privately")).toBeVisible();
      await page.getByText("Hide chart").click();
      await expect(page.getByText("50%", { exact: true })).toBeVisible();
      await page.getByText("Show chart").click();
      await page.getByText("What can we conclude?").click();
      await expect(q).toHaveValue("What can we conclude?");
      await q.fill("");
      await expect.poll(() => sent).toBe(1);
      await page.screenshot({
        path: "ai7-test-results/answer-" + width + ".png",
      });
      expect(
        await page.evaluate(
          () => document.body.scrollWidth <= window.innerWidth,
        ),
      ).toBeTruthy();
      await page.getByText("New chat").click();
      if (width < 1100) await page.getByLabel("Chat history").click();
      await page.getByTitle("North coast intake").click();
      await expect(page.getByText("50%", { exact: true })).toBeVisible();
      expect(errors).toEqual([]);
    },
  );
}

test("a compound download uses the correct saved versions without a model call", async ({
  page,
}) => {
  const exports = [],
    others = [];
  const turns = ["director", "field"].map((id) => ({
    id,
    chat_id: "memo",
    title: "Briefing",
    mode: "research",
    source: "web",
    versions: [],
    language: "English",
    coverage: "complete",
    verification: "not_required",
    question: "Draft",
    blocks: [{ text: id, refs: [] }],
    sources: [],
    series: [],
    trail: [],
  }));
  await page.route("**/api/ai-7/**", async (route) => {
    const path = new URL(route.request().url()).pathname.slice(
      "/api/ai-7".length,
    );
    if (path === "/readiness")
      return route.fulfill({ json: { configured: true } });
    if (path === "/history") return route.fulfill({ json: [turns[0]] });
    if (path === "/history/memo")
      return route.fulfill({ json: { turns, files: [] } });
    if (path.includes("/export/")) {
      exports.push(path);
      return route.fulfill({
        contentType: "application/octet-stream",
        body: "download",
      });
    }
    others.push(path);
    return route.fulfill({ status: 404 });
  });
  await page.goto("/e2e/ai7-fixture.html");
  await page.getByTitle("Briefing").click();
  await expect(page.getByText("field", { exact: true })).toBeVisible();
  const q = page.getByLabel("Message AI-7");
  await q.fill(
    "Export the earlier director draft to Word and the latest version as PDF.",
  );
  await q.press("Enter");
  await expect
    .poll(() => exports)
    .toEqual([
      "/history/memo/director/export/docx",
      "/history/memo/field/export/pdf",
    ]);
  expect(others).toEqual([]);
});

test("a complete partition displays exact counts in a compact chart", async ({
  page,
}) => {
  await page.route("**/api/ai-7/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/readiness"))
      return route.fulfill({ json: { configured: true } });
    if (!path.endsWith("/chat")) return route.fulfill({ json: [] });
    const turn = {
      ...route.request().postDataJSON(),
      title: "Case completion",
      language: "English",
      coverage: "complete",
      trace: { premises_only: true },
      blocks: [{ text: "126 completed, 54 open.", refs: [] }],
      sources: [
        {
          id: "CALC",
          group: "calculation",
          title: "Calculation",
          excerpt: "180 cases",
        },
      ],
      series: [
        {
          metric: "Status",
          unit: "cases",
          population: "180",
          period: "Scenario",
          kind: "donut",
          points: [
            { label: "Completed", value: 126, source: "CALC" },
            { label: "Open", value: 54, source: "CALC" },
          ],
        },
      ],
      trail: [],
      show_visual: true,
      suggestions: [],
    };
    return route.fulfill({ json: { turn, saved: true } });
  });
  await page.goto("/e2e/ai7-fixture.html");
  const q = page.getByLabel("Message AI-7");
  await q.fill("Show the proportions.");
  await q.press("Enter");
  await expect(page.locator(".recharts-pie-sector")).toHaveCount(2);
  await expect(page.locator(".recharts-legend-wrapper")).toContainText(
    "Completed · 126",
  );
  await expect(page.locator(".recharts-legend-wrapper")).toContainText(
    "Open · 54",
  );
});

for (const mode of ["grouped", "scatter", "stacked", "incompatible"]) {
  test("chart data alignment " + mode, async ({ page }) => {
    const series = ["East", "West"].map((place, i) => ({
      metric: mode === "scatter" ? ["Visits", "Sales"][i] : "Count",
      unit: "cases",
      population: mode === "scatter" ? "Office" : place,
      period: "2025",
      kind: "bar",
      points: ["A", "B", "C"].map((label, n) => ({
        label,
        value: 10 + n + i,
        source: mode === "incompatible" && i ? "Y" : "X",
      })),
    }));
    if (mode === "stacked") {
      series.splice(1);
      series[0].points.pop();
      series[0].partition = true;
    }
    await page.route("**/api/ai-7/**", async (route) => {
      const path = new URL(route.request().url()).pathname;
      if (path.endsWith("/readiness"))
        return route.fulfill({ json: { configured: true } });
      if (!path.endsWith("/chat")) return route.fulfill({ json: [] });
      return route.fulfill({
        json: {
          saved: true,
          turn: {
            ...route.request().postDataJSON(),
            title: mode,
            language: "English",
            coverage: "complete",
            blocks: [{ text: "Office results", refs: ["X"] }],
            series,
            sources: ["X", "Y"].map((id) => ({
              id,
              title: id,
              excerpt: "Source totals",
              group: "web",
            })),
            trail: [],
            show_visual: true,
            suggestions: [],
          },
        },
      });
    });
    await page.goto("/e2e/ai7-fixture.html");
    const q = page.getByLabel("Message AI-7");
    await q.fill("Compare results using " + mode + " graphics");
    await q.press("Enter");
    await expect(page.locator("figure")).toHaveCount(
      mode === "incompatible" ? 2 : 1,
    );
    await expect(
      page.locator(
        mode === "scatter"
          ? ".recharts-scatter-symbol"
          : ".recharts-bar-rectangle",
      ),
    ).toHaveCount(mode === "scatter" ? 3 : mode === "stacked" ? 2 : 6);
    await expect(page.getByText("Office results")).toBeVisible();
  });
}

for (const width of [390, 1366]) {
  test('officer guidance preserves selected evidence and waits for send at ' + width, async ({page}) => {
    await page.setViewportSize({width,height:1050});
    const requests=[];
    const turn={id:'f97a6c47-1ca5-4e0a-8f82-f99a5bef4db3',chat_id:'4232abbd-3b16-44bd-b08a-3b28128ee630',title:'Pilkada intake',question:'Compare intake',mode:'research',source:'documents',versions:['7ab0d210-ab08-4f10-81c2-ced76dc33adc'],language:'English',coverage:'complete',verification:'reviewed',blocks:[{text:'There were 1,254 temuan and 5,727 laporan. A registration difference remains unexplained.',refs:['S']}],sources:[{id:'S',title:'Selected bulletin',group:'documents',excerpt:'1.254 temuan dan 5.727 laporan.'}],series:[{kind:'bar',metric:'Intake by origin',unit:'cases',population:'Pilkada',period:'Source snapshot',points:[{label:'Temuan',value:1254,source:'S'},{label:'Laporan',value:5727,source:'S'}]}],show_visual:true,trail:[]};
    await page.route('**/api/ai-7/**',async route=>{
      const path=new URL(route.request().url()).pathname.slice('/api/ai-7'.length);
      if(path==='/readiness')return route.fulfill({json:{configured:true,management:true,radar:true}});
      if(path==='/history')return route.fulfill({json:[turn]});
      if(path==='/chat'){
        const req=route.request().postDataJSON();requests.push(req);
        return route.fulfill({json:{turn:{...turn,...req,id:'b7858733-8e47-4dd6-87b1-a8b8d75e7160',blocks:[{text:'**Proposed next action**\n- [ ] Prepare a reconciliation worksheet.\n\n**Suggested role**\nReporting officer for review.\n\n**Verify first**\nConfirm the same cutoff and counting rules.\n\n**Completion evidence**\nReconciled records or documented unresolved differences.\n\n**Authority and deadlines**\nVerify before any official step.\n\n<input type="text" value="untrusted">',refs:['S']}]},saved:true}});
      }
      return route.fulfill({json:{turns:[turn],files:[]}});
    });
    await page.route('**/api/dania-knowledge/documents', route=>route.fulfill({json:[]}));
    await page.goto('/e2e/ai7-fixture.html');
    if(width<1100)await page.getByLabel('Chat history').click();
    await page.getByTitle('Pilkada intake').click();
    await expect(page.locator('.recharts-bar')).toBeVisible();
    await page.getByText('Data & sources',{exact:true}).click();
    const row=page.locator('.a7data tr').first();
    await expect(row).toContainText('Temuan');await expect(row).toContainText('1,254');
    const sizes=await row.evaluate(el=>[...el.cells].map(c=>[c.scrollWidth,c.clientWidth]));
    expect(sizes[1][0]).toBe(sizes[1][1]);
    await page.getByRole('button',{name:'Next steps',exact:true}).click();
    const composer=page.getByLabel('Message AI-7');
    await expect(composer).toHaveValue(/what should Bawaslu officers do next/);
    expect(requests).toHaveLength(0);
    await composer.fill('');
    await page.getByRole('button',{name:'Draft checklist',exact:true}).click();
    await expect(composer).toHaveValue(/Draft a practical checklist/);
    expect(requests).toHaveLength(0);
    await composer.press('Enter');
    await expect(page.locator('.a7body').last()).toContainText('Prepare a reconciliation worksheet.');
    await expect(page.locator('.a7body input[type=checkbox]')).toBeDisabled();
    await expect(page.locator('.a7body input[type=text]')).toHaveCount(0);
    expect(requests).toHaveLength(1);
    expect(requests[0].reference).toBe(turn.id);
    expect(requests[0].source).toBe('documents');
    expect(requests[0].versions).toEqual(turn.versions);
    await page.screenshot({path:'ai7-test-results/decision-'+width+'.png',fullPage:true});
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
  });
}
