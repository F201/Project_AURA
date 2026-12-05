/**
 * Spawns a child process completely hidden on Windows (CREATE_NO_WINDOW,
 * no console popup flashes) while piping all stdout/stderr cleanly into PM2 logs.
 */
const { spawn } = require("child_process");

const [, , cmd, ...args] = process.argv;
if (!cmd) {
  console.error("Usage: node run_hidden.js <executable> [args...]");
  process.exit(1);
}

const child = spawn(cmd, args, {
  stdio: ["ignore", "pipe", "pipe"],
  windowsHide: true,
  shell: false,
});

if (child.stdout) child.stdout.pipe(process.stdout);
if (child.stderr) child.stderr.pipe(process.stderr);

child.on("error", (err) => {
  console.error(`[run_hidden] Failed to launch ${cmd}: ${err.message}`);
  process.exit(1);
});

child.on("exit", (code, signal) => {
  if (signal) process.kill(process.pid, signal);
  process.exit(code ?? 0);
});

for (const sig of ["SIGINT", "SIGTERM"]) {
  process.on(sig, () => {
    try {
      child.kill(sig);
    } catch {}
  });
}
