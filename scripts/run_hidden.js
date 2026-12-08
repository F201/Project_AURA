/**
 * Spawns a child process completely hidden on Windows (CREATE_NO_WINDOW,
 * no console popup flashes) while piping all stdout/stderr cleanly into PM2 logs.
 */
const fs = require("fs");
const { spawn } = require("child_process");

const [, , cmd, ...args] = process.argv;
if (!cmd) {
  console.error("Usage: node run_hidden.js <executable> [args...]");
  process.exit(1);
}

// Strip ephemeral local shell proxies or deleted temp CA bundles so PM2 daemons never break
const cleanEnv = { ...process.env };
for (const key of ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"]) {
  if (cleanEnv[key] && /(127\.0\.0\.1|localhost)/i.test(cleanEnv[key])) {
    delete cleanEnv[key];
  }
}
for (const key of ["SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "NODE_EXTRA_CA_CERTS"]) {
  if (cleanEnv[key] && !fs.existsSync(cleanEnv[key])) {
    delete cleanEnv[key];
  }
}
cleanEnv.NO_PROXY = cleanEnv.NO_PROXY || "localhost,127.0.0.1,::1";

const child = spawn(cmd, args, {
  stdio: ["ignore", "pipe", "pipe"],
  windowsHide: true,
  shell: false,
  env: cleanEnv,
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
