// Thin client for `membra gateway`. Detection runs in the gateway (Python), so
// every language gets the same rules and policy. Fails closed: any transport or
// protocol error throws instead of letting content through.

export class MembraError extends Error {}

export class MembraBlocked extends MembraError {
  constructor(decision) {
    super(`Membra ${decision.action} (${decision.stage}): ${decision.reason}`);
    this.decision = decision;
  }
}

const ACTIONS = new Set(["allow", "warn", "redact", "ask", "block"]);

export class Membra {
  constructor({ url = "http://127.0.0.1:8100", token = "", timeoutMs = 10000, approver } = {}) {
    this.url = url.replace(/\/+$/, "");
    this.token = token;
    this.timeoutMs = timeoutMs;
    this.approver = approver;
  }

  async check(payload) {
    let response, body;
    try {
      response = await fetch(`${this.url}/membra/v1/check`, {
        method: "POST",
        headers: { "content-type": "application/json", ...(this.token && { "x-membra-key": this.token }) },
        body: JSON.stringify(payload),
        signal: AbortSignal.timeout(this.timeoutMs),
        redirect: "error",
      });
      body = await response.json();
    } catch (cause) {
      throw new MembraError("could not reach the Membra gateway", { cause });
    }
    if (!response.ok || !ACTIONS.has(body.action)) {
      throw new MembraError(`Membra gateway error (HTTP ${response.status})`);
    }
    return body;
  }

  checkInput(text) { return this.check({ stage: "input", text }); }
  checkOutput(text) { return this.check({ stage: "output", text }); }
  checkToolCall(tool, args) { return this.check({ stage: "tool_call", tool, args }); }
  checkToolResult(tool, text) { return this.check({ stage: "tool_result", tool, text }); }

  /** Throw unless the decision lets content through (asking the approver if needed). */
  async enforce(decision) {
    if (decision.action === "block") throw new MembraBlocked(decision);
    if (decision.action === "ask" && !(this.approver && (await this.approver(decision)) === true)) {
      throw new MembraBlocked(decision);
    }
    return decision;
  }

  /** Wrap `async (args) => result` so arguments and results are inspected. */
  guardTool(name, fn) {
    return async (args, ...rest) => {
      const before = await this.enforce(await this.checkToolCall(name, args));
      const result = await fn(before.action === "redact" ? before.args : args, ...rest);
      const text = typeof result === "string" ? result : JSON.stringify(result) ?? "";
      const after = await this.enforce(await this.checkToolResult(name, text));
      if (after.action !== "redact") return result;
      return after.text; // redacted results are returned as text
    };
  }
}
