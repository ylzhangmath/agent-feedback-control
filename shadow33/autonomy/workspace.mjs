// One native DSH function. The model supplies the entire command, including any source changes.
export const name = "dev-workspace";
export const inject = ["tools"];

export function apply(ctx) {
  ctx.tools.guard(exec => exec.name === "workspace_shell" ? undefined : "Outside this local trial");
  ctx.tools.register({
    name: "workspace_shell",
    description: "Run your own foreground bash command in the work directory. Use Python 3.14 standard library, shell, and heredocs to inspect, edit, run and test. Files persist. No network, background processes or access outside the project. Output limited to 4096 bytes. Run one call per response.",
    parameters: {
      type: "object", properties: {command: {type: "string"}},
      required: ["command"], additionalProperties: false
    },
    output: {
      schema: {type: "object", properties: {text: {type: "string"}},
               required: ["text"], additionalProperties: false},
      render: (_, result) => [{type: "text", text: result.text}]
    },
    async execute(args, exec) {
      const response = await fetch(process.env.DEEPSEEK_BASE_URL + "/tool", {
        method: "POST", body: JSON.stringify({command: args.command, id: exec.callId}),
        signal: exec.signal
      });
      if (!response.ok) throw new Error("Local trial closed");
      return await response.json();
    }
  });
}
