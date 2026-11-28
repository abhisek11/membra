export type Action = "allow" | "warn" | "redact" | "ask" | "block";
export type Stage = "input" | "output" | "tool_call" | "tool_result" | "tool_definition";

export interface Finding { category: string; rule_id: string; message: string; score: number; detector: string; }
export interface Decision {
  action: Action; stage: Stage; reason: string; findings: Finding[];
  text?: string; args?: unknown; tool?: string; monitor_only?: boolean; would_be?: Action;
}
export interface CheckPayload { stage: Stage; text?: string; tool?: string; args?: unknown; schema?: unknown; }
export interface Options {
  url?: string; token?: string; timeoutMs?: number;
  approver?: (decision: Decision) => boolean | Promise<boolean>;
}

export class MembraError extends Error {}
export class MembraBlocked extends MembraError { decision: Decision; constructor(decision: Decision); }
export class Membra {
  constructor(options?: Options);
  check(payload: CheckPayload): Promise<Decision>;
  checkInput(text: string): Promise<Decision>;
  checkOutput(text: string): Promise<Decision>;
  checkToolCall(tool: string, args: unknown): Promise<Decision>;
  checkToolResult(tool: string, text: string): Promise<Decision>;
  enforce(decision: Decision): Promise<Decision>;
  guardTool<A>(name: string, fn: (args: A, ...rest: unknown[]) => unknown): (args: A, ...rest: unknown[]) => Promise<unknown>;
}
