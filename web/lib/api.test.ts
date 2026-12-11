import { test } from "node:test";
import assert from "node:assert/strict";
import { apiFailure } from "./api.ts";

test("a bare 500 names a stopped API; other statuses are reported as they are", () => {
  assert.match(apiFailure(500), /isn't running/);
  assert.equal(apiFailure(404), "The API answered 404.");
});
