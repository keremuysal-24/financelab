// Run with: npm test  (Node's built-in test runner; Node strips the TypeScript types itself)
import { test } from "node:test";
import assert from "node:assert/strict";
import { parseFrontmatter } from "./content.ts";

test("reads key: value lines and returns the rest as the body", () => {
  const { data, body } = parseFrontmatter("---\ntitle: IS-LM: the basics\ndate: 2026-11-28\n---\n# Hello\n");
  assert.deepEqual(data, { title: "IS-LM: the basics", date: "2026-11-28" }); // only the first colon splits
  assert.equal(body, "# Hello\n");
});

test("a file without front matter is all body", () => {
  assert.deepEqual(parseFrontmatter("# Hello"), { data: {}, body: "# Hello" });
});
