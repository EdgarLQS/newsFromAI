import test from "node:test";
import assert from "node:assert/strict";
import { assertPublicHttpUrl, verifySources } from "../src/pipeline/sources.ts";
import type { NewsItem } from "../src/types.ts";

test("拒绝本地与私网 URL", () => {
  for (const url of ["http://127.0.0.1/a", "http://localhost/a", "http://192.168.1.1/a", "file:///tmp/a"]) {
    assert.throws(() => assertPublicHttpUrl(url), /外部 HTTP|私网/);
  }
});

test("来源核验记录状态码和检查时间", async () => {
  const items: NewsItem[] = [{ id: "news-1", title: "A", url: "https://example.com/a", source: "X", summary: "Y", score: 234, comments: 113 }];
  const records = await verifySources(
    items,
    async () => new Response("ok", { status: 200 }),
    async () => [{ address: "93.184.216.34", family: 4 }],
  );
  assert.equal(records[0].status, "verified");
  assert.equal(records[0].httpStatus, 200);
  assert.equal(records[0].score, 234);
  assert.equal(records[0].comments, 113);
  assert.match(records[0].checkedAt, /^\d{4}-/);
});
