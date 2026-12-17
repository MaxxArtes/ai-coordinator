// DUET-034: a função run() do plugin OpenCode (plugins/opencode/src/index.ts, linhas 50-79 na main 66b1190),
// copiada sem os tipos, chamando o comando instalado imitado por shim.sh. Mostra a mensagem que o agente recebe.
import { execFile } from "node:child_process"; import { promisify } from "node:util";
const execFileAsync = promisify(execFile);
const command = process.argv[2]; const args = process.argv.slice(3);
const run = async (args) => {
  try {
    const { stdout } = await execFileAsync(command, args, { env: process.env, timeout: 60000, maxBuffer: 2 * 1024 * 1024, encoding: "utf8" });
    return JSON.parse(stdout.trim());
  } catch (error) {
    const failure = error;
    if (failure.stdout) {
      let parsed; try { parsed = JSON.parse(failure.stdout.trim()); } catch { parsed = undefined; }
      if (parsed !== undefined) {
        if (typeof parsed === "object" && parsed !== null && "error" in parsed) {
          const message = parsed.error; if (typeof message === "string") throw new Error(message);
        }
        return parsed;
      }
    }
    throw new Error(failure.message || failure.stderr || "ai-coordinator command failed");
  }
};
try { const r = await run(args); console.log(JSON.stringify({ ok: true, result: r })); }
catch (e) { console.log(JSON.stringify({ ok: false, agent_sees_chars: e.message.length, has_traceback: e.message.includes("Traceback"), leaks_secret: e.message.includes("SEGREDO123456"), first: e.message.slice(0, 90) })); }
