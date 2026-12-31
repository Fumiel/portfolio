import { describe, expect, test } from "vitest";
import { contentProblems, privateMarker, releaseProblems } from "./check.ts";
import {
  confirmed,
  hidden,
  missing,
  none,
  sample,
  type Content,
  type Work,
} from "./schema.ts";
import { source } from "./source.ts";
import {
  claimsBy,
  experienceContent,
  inLocale,
  publicContent,
  workPath,
} from "./view.ts";

const copy = () => structuredClone(source);
const work = (content: Content, id: string) =>
  content.works.find((w) => w.id === id)!;

/** A copy with one mistake in it. */
function broken(change: (docs: Work, content: Content) => void) {
  const content = copy();
  change(work(content, "sample-docs"), content);
  return contentProblems(content).join("\n");
}

/** Sample data rewritten as if the person had confirmed all of it. */
function released(): Content {
  const approve = (value: unknown): unknown => {
    if (typeof value === "string")
      return value
        .replaceAll(/（仮）|架空|見本/g, "")
        .replaceAll("example.com", "portfolio.test")
        .replace("/sample/", "/files/")
        .replace(/^sample-/, "");
    if (Array.isArray(value)) return value.map(approve);
    if (typeof value !== "object" || value === null) return value;
    const entries = Object.entries(value).map(([k, v]) => [k, approve(v)]);
    const next = Object.fromEntries(entries);
    if (next.state === "sample") next.state = "confirmed";
    return next.state === "missing" ? none : next;
  };
  return approve(copy()) as Content;
}

describe("one source", () => {
  test("a change reaches the Index, the detail page and the Experience", () => {
    const edited = copy();
    work(edited, "sample-docs").title = sample({ ja: "変更後の名前" });
    const own = work(edited, "sample-docs").claims[0];
    own.text = sample({ ja: "変更後の担当" });

    const view = publicContent(edited);
    const page = view.works.find((w) => w.id === "sample-docs")!;
    const scene = experienceContent(view).works.find(
      (w) => w.id === "sample-docs",
    )!;
    for (const item of [page, scene])
      expect(item.title).toEqual(sample({ ja: "変更後の名前" }));
    expect(claimsBy(page, "self")[0].text).toEqual(own.text);
    expect(scene.own[0].text).toEqual(own.text);
    expect(scene.path).toBe(page.path);
  });

  test("own work and team results stay apart", () => {
    const view = publicContent(source);
    for (const item of experienceContent(view).works) {
      expect(item.own.length).toBeGreaterThan(0);
      expect(item.own.every((c) => c.subject === "self")).toBe(true);
      expect(item.team.every((c) => c.subject === "team")).toBe(true);
    }
  });

  test("the order follows the profile and does not change the source", () => {
    const edited = copy();
    edited.profile.featured = ["sample-robot"];
    expect(publicContent(edited).works.map((w) => w.id)).toEqual([
      "sample-robot",
      "sample-agent-study",
      "sample-docs",
    ]);
    expect(edited.works[0].id).toBe("sample-agent-study");
  });

  test("languages share IDs and a missing translation is visible", () => {
    expect(inLocale({ ja: "名前", en: "Name" }, "en")).toEqual({
      lang: "en",
      value: "Name",
    });
    expect(inLocale({ ja: "名前" }, "en")).toEqual({
      lang: "ja",
      value: "名前",
    });
    expect(workPath({ id: "a", kind: "research" })).toBe("/research/a/");
  });
});

describe("private values", () => {
  test("the source has them and no public view does", () => {
    expect(JSON.stringify(source)).toContain(privateMarker);
    const view = publicContent(source);
    for (const output of [view, experienceContent(view)]) {
      expect(JSON.stringify(output)).not.toContain(privateMarker);
      expect(JSON.stringify(output)).not.toContain("sample-hidden");
    }
  });

  test("a property nobody listed stays in", () => {
    const edited = copy();
    Object.assign(edited.profile, { phone: "000" });
    Object.assign(work(edited, "sample-docs"), { customer: "000" });
    Object.assign(work(edited, "sample-docs").claims[0], { memo: "000" });
    expect(publicContent(edited)).toEqual(publicContent(source));
  });

  test("private evidence takes its references with it", () => {
    const docs = publicContent(source).works.find(
      (w) => w.id === "sample-docs",
    )!;
    expect(docs.evidence.map((e) => e.id)).toEqual(["code", "slides"]);
    const claim = docs.claims.find((c) => c.id === "own-private")!;
    expect(claim).toMatchObject({ text: { state: "private" }, evidence: [] });
  });

  test("private, missing and none remain different", () => {
    const works = publicContent(source).works;
    const robot = works.find((w) => w.id === "sample-robot")!;
    const study = works.find((w) => w.id === "sample-agent-study")!;
    expect(robot.failures).toEqual({ state: "private" });
    expect(study.next).toEqual({ state: "missing" });
    expect(study.team).toEqual({ state: "none" });
  });
});

describe("checks", () => {
  test("the current data has no mistakes", () => {
    expect(contentProblems(source)).toEqual([]);
  });

  test.each<[string, string, (docs: Work, content: Content) => void]>([
    ["same ID", "used twice", (_, c) => void c.works.push(c.works[0])],
    ["ID in a URL", "in a URL", (d) => void (d.id = "Sample Docs")],
    [
      "private work on the front",
      "not a public work",
      (_, c) => void c.profile.featured.push("sample-hidden"),
    ],
    [
      "no own contribution",
      "own contribution",
      (d) => void (d.claims = d.claims.filter((c) => c.subject === "team")),
    ],
    ["team result alone", "has no team", (d) => void (d.team = none)],
    [
      "unsupported result",
      "has no evidence",
      (d) => void (d.claims.find((c) => c.stage === "verified")!.evidence = []),
    ],
    [
      "result supported only by private evidence",
      "release is verified, but has no evidence",
      (d) => void (d.evidence[1].audience = "private"),
    ],
    [
      "result supported only by evidence that says nothing",
      "release is verified, but has no evidence",
      (d) => void Object.assign(d.evidence[1], { title: hidden(), url: none }),
    ],
    [
      "own contribution that is only private",
      "own contribution",
      (d) => {
        for (const c of d.claims) if (c.subject === "self") c.text = hidden();
      },
    ],
    [
      "unknown evidence",
      "unknown evidence",
      (d) => void d.claims[0].evidence.push("nowhere"),
    ],
    ["empty text", "is empty", (d) => void (d.role = sample({ ja: " " }))],
    [
      "impossible date",
      "not a date",
      (d) => void (d.checked = sample("2030-02-31")),
    ],
    [
      "reversed period",
      "ends before",
      (d) => void (d.period = sample({ from: "2030-02", to: "2030-01" })),
    ],
    [
      "unsafe link",
      "not a public link",
      (d) => void (d.evidence[0].url = confirmed("javascript:alert(1)")),
    ],
    [
      "real link among samples",
      "must use example.com",
      (d) => void (d.evidence[0].url = sample("https://example.com.test/")),
    ],
    [
      "real private value",
      "must not be in the repository",
      (d) => void (d.role = hidden({ ja: "本当の値" })),
    ],
    [
      "real value in a private item",
      "customer.title: a private value must not be in the repository",
      (d) => void (d.evidence[2].title = confirmed({ ja: "本当の値" })),
    ],
    [
      "real value in a private work",
      "sample-hidden.role: a private value must not be in the repository",
      (_, c) =>
        void (work(c, "sample-hidden").role = confirmed({ ja: "本当の値" })),
    ],
    ["empty list", "is empty", (d) => void (d.technologies = sample([]))],
    [
      "private value made public",
      "private value is marked",
      (d) => void (d.role = sample({ ja: privateMarker + "role" })),
    ],
  ])("%s", (_, message, change) => {
    expect(broken(change)).toContain(message);
  });
});

describe("allowed", () => {
  test.each<[string, (docs: Work, content: Content) => void]>([
    [
      "private evidence next to public evidence",
      (d) =>
        void d.claims
          .find((c) => c.id === "release")!
          .evidence.push("customer"),
    ],
    [
      "a named source without a public link",
      (d) => void (d.evidence[1].url = hidden()),
    ],
    [
      "an own contribution that is still to be written",
      (d) => {
        for (const c of d.claims) if (c.subject === "self") c.text = missing;
      },
    ],
    [
      "private evidence in a private work",
      (_, c) => {
        const secret = work(c, "sample-hidden");
        secret.evidence = [structuredClone(c.works[1].evidence[2])];
        Object.assign(secret.claims[0], {
          stage: "verified",
          evidence: ["customer"],
        });
      },
    ],
  ])("%s", (_, change) => {
    expect(broken(change)).toBe("");
  });
});

describe("release", () => {
  test("the current sample data is refused", () => {
    const problems = releaseProblems(source).join("\n");
    expect(problems).toContain("profile.name: is sample data");
    expect(problems).toContain("sample-docs: is a sample ID");
    expect(problems).toContain("sample-agent-study.next: is not written yet");
    expect(problems).not.toContain("sample-hidden");
  });

  test("fully confirmed data passes", () => {
    expect(releaseProblems(released())).toEqual([]);
  });

  test("one forgotten value is found", () => {
    const content = released();
    content.works[1].role = sample({ ja: "担当" });
    content.works[2].next = missing;
    content.profile.headline = confirmed({ ja: "架空の開発者" });
    expect(releaseProblems(content)).toEqual([
      "content.profile.headline: is confirmed, but reads like sample data",
      "content.works.docs.role: is sample data",
      "content.works.robot.next: is not written yet",
    ]);
  });
});
