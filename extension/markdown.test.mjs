import assert from "node:assert/strict";
import { parseBlocks, parseInline } from "./markdown.js";

assert.deepEqual(parseInline("a **b** `c` *d* [e](https://x.io/p?q=1) f"), [
  { t: "text", v: "a " }, { t: "b", v: "b" }, { t: "text", v: " " }, { t: "code", v: "c" },
  { t: "text", v: " " }, { t: "i", v: "d" }, { t: "text", v: " " },
  { t: "a", v: "e", href: "https://x.io/p?q=1" }, { t: "text", v: " f" },
]);
// Not links: dangerous schemes stay plain text. Stray asterisks and snake_case stay text.
assert.deepEqual(parseInline("[x](javascript:alert(1))"), [{ t: "text", v: "[x](javascript:alert(1))" }]);
assert.deepEqual(parseInline("2 * 3 * 4 and snake_case_name"), [{ t: "text", v: "2 * 3 * 4 and snake_case_name" }]);
assert.deepEqual(parseInline("<img src=x onerror=alert(1)>"), [{ t: "text", v: "<img src=x onerror=alert(1)>" }]);

const blocks = parseBlocks("# Title\n\nFirst line\nsecond line\n\n1. one\n2. two\n   - nested\n\n- a\n- b\n\n```\ncode **not bold**\n```\nend");
assert.deepEqual(blocks.map((b) => b.t), ["h", "p", "list", "list", "code", "p"]);
assert.equal(blocks[0].level, 1);
assert.equal(blocks[1].inline[0].v, "First line\nsecond line");
assert.equal(blocks[2].ordered, true);
assert.deepEqual(blocks[2].items.map((i) => i.depth), [0, 0, 1]);
assert.deepEqual(blocks[2].items.map((i) => i.ordered), [true, true, false]); // a bullet nested in a numbered list
assert.equal(blocks[3].ordered, false);
assert.equal(blocks[4].v, "code **not bold**");

// An unfinished code fence must not hang or swallow the rest silently.
assert.equal(parseBlocks("```\nopen").length, 1);
assert.deepEqual(parseBlocks(""), []);
console.log("markdown ok");
