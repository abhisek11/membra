// Ask the `membra` CLI for a verdict. Every failure path blocks the call.
import { spawn } from "node:child_process";

export function evaluate(event, { command = process.env.MEMBRA_BIN || "membra", timeoutMs = 10000 } = {}) {
  const blocked = (why) => ({ block: true, blockReason: `Membra could not inspect this call: ${why}` });
  return new Promise((resolve) => {
    let child;
    try {
      child = spawn(command, ["hook", "openclaw"], { stdio: ["pipe", "pipe", "ignore"], timeout: timeoutMs });
    } catch (error) {
      resolve(blocked(error.message));
      return;
    }
    let output = "";
    child.stdout.on("data", (chunk) => { output += chunk; });
    child.on("error", (error) => resolve(blocked(error.message)));
    child.stdin.on("error", () => {});
    child.on("close", (code) => {
      if (code !== 0) return resolve(blocked(`membra exited with ${code}`));
      try {
        const verdict = JSON.parse(output);
        if (verdict === null || typeof verdict !== "object" || Array.isArray(verdict)) throw new Error("bad shape");
        resolve(verdict);
      } catch {
        resolve(blocked("unreadable reply"));
      }
    });
    child.stdin.end(JSON.stringify({ toolName: event.toolName, params: event.params }));
  });
}
