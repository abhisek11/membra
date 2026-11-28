// Starts a real gateway: set MEMBRA_PYTHON to an interpreter with membra installed.
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { Membra, MembraBlocked, MembraError } from "../index.js";

const python = process.env.MEMBRA_PYTHON || "python3";
let gateway, client;

before(async () => {
  gateway = spawn(python, ["-m", "membra", "gateway", "--port", "0"], {
    env: { ...process.env, MEMBRA_HOME: process.env.MEMBRA_HOME || "/tmp/membra-js-test" },
    stdio: ["ignore", "ignore", "pipe"],
  });
  const url = await new Promise((resolve, reject) => {
    let seen = "";
    gateway.stderr.on("data", (d) => {
      seen += d;
      const match = seen.match(/on (http:\/\/[\d.:]+)/);
      if (match) resolve(match[1]);
    });
    gateway.on("exit", () => reject(new Error(`gateway exited: ${seen}`)));
  });
  client = new Membra({ url });
});

after(() => gateway.kill());

test("blocks a destructive command", async () => {
  assert.equal((await client.checkToolCall("bash", { command: "rm -rf /" })).action, "block");
});

test("guardTool stops the call and cleans results", async () => {
  let ran = 0;
  const shell = client.guardTool("bash", async ({ command }) => { ran += 1; return command; });
  await assert.rejects(shell({ command: "rm -rf /" }), MembraBlocked);
  assert.equal(ran, 0);
  assert.equal(await shell({ command: "ls" }), "ls");
});

test("fails closed when the gateway is unreachable", async () => {
  await assert.rejects(new Membra({ url: "http://127.0.0.1:1" }).checkInput("hi"), MembraError);
});
