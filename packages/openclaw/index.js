import { definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";
import { evaluate } from "./bridge.js";

export default definePluginEntry({
  id: "membra",
  name: "Membra Guard",
  description: "Blocks or asks for approval on risky tool calls.",
  register(api) {
    api.on("before_tool_call", (event) => evaluate(event), { priority: 100 });
  },
});
