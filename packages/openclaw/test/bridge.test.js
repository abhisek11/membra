// Set MEMBRA_BIN to the membra executable.
import { test } from "node:test";
import assert from "node:assert/strict";
import { evaluate } from "../bridge.js";

const call = (command) => ({ toolName: "exec", params: { command } });

test("blocks, asks and allows", async () => {
  assert.equal((await evaluate(call("rm -rf /"))).block, true);
  assert.ok((await evaluate(call("sudo ls"))).requireApproval);
  assert.deepEqual(await evaluate(call("ls")), {});
});

test("fails closed when membra is missing", async () => {
  assert.equal((await evaluate(call("ls"), { command: "/no/such/membra" })).block, true);
});
