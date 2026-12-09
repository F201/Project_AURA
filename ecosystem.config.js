/**
 * PM2 ecosystem — AURA multi-service launcher (zero console popups on Windows).
 *
 * Always starts `ai-service` (SQLite + Research + Local Voice API) and `dashboard`.
 * Automatically includes `token-server` & `voice-agent` ONLY when LIVEKIT_URL and
 * LIVEKIT_API_KEY are configured in `.env`.
 */
const fs = require("fs");
const path = require("path");

const ROOT = __dirname;
const RUN_HIDDEN = path.resolve(ROOT, "scripts", "run_hidden.js");
const DELUSION_VENV_PY = path.resolve(ROOT, "..", "backend", ".venv", "Scripts", "python.exe");
const VITE_BIN = path.resolve(ROOT, "dashboard", "node_modules", "vite", "bin", "vite.js");

function resolvePython(serviceDir) {
  const candidates = [
    path.resolve(ROOT, serviceDir, "venv", "Scripts", "python.exe"),
    path.resolve(ROOT, serviceDir, ".venv", "Scripts", "python.exe"),
    path.resolve(ROOT, "venv", "Scripts", "python.exe"),
    path.resolve(ROOT, ".venv", "Scripts", "python.exe"),
    DELUSION_VENV_PY,
    "python",
  ];
  for (const c of candidates) {
    if (c === "python" || fs.existsSync(c)) return c;
  }
  return "python";
}

function readEnvFile(envPath) {
  const out = {};
  if (!fs.existsSync(envPath)) return out;
  for (const line of fs.readFileSync(envPath, "utf8").split(/\r?\n/)) {
    const m = line.match(/^\s*([A-Za-z0-9_]+)\s*=\s*(.*)\s*$/);
    if (m) out[m[1]] = m[2].trim();
  }
  return out;
}

const envVars = readEnvFile(path.resolve(ROOT, ".env"));
const HAS_LIVEKIT = Boolean(envVars.LIVEKIT_URL && envVars.LIVEKIT_API_KEY && envVars.LIVEKIT_API_SECRET);

const AI_PYTHON = resolvePython("ai-service");
const VOICE_PYTHON = resolvePython("voice-agent");
const PYTHONPATH = `${ROOT}${path.delimiter}${path.resolve(ROOT, "ai-service")}`;

const apps = [
  {
    name: "ai-service",
    cwd: path.resolve(ROOT, "ai-service"),
    script: RUN_HIDDEN,
    args: [AI_PYTHON, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"],
    watch: false,
    autorestart: true,
    max_restarts: 10,
    restart_delay: 2000,
    windowsHide: true,
    env: {
      PYTHONPATH,
      PYTHONUNBUFFERED: "1",
      PYTHONIOENCODING: "utf-8",
    },
  },
  {
    name: "dashboard",
    cwd: path.resolve(ROOT, "dashboard"),
    script: VITE_BIN,
    args: ["--host"],
    watch: false,
    autorestart: true,
    max_restarts: 5,
    restart_delay: 3000,
    windowsHide: true,
    env: {
      BROWSER: "none",
    },
  },
];

if (HAS_LIVEKIT) {
  apps.push(
    {
      name: "token-server",
      cwd: path.resolve(ROOT, "voice-agent"),
      script: RUN_HIDDEN,
      args: [VOICE_PYTHON, "token_server.py"],
      watch: false,
      autorestart: true,
      max_restarts: 10,
      restart_delay: 2000,
      windowsHide: true,
      env: {
        PYTHONUNBUFFERED: "1",
        PYTHONIOENCODING: "utf-8",
      },
    },
    {
      name: "voice-agent",
      cwd: path.resolve(ROOT, "voice-agent"),
      script: RUN_HIDDEN,
      args: [VOICE_PYTHON, "agent.py", "start"],
      watch: false,
      autorestart: true,
      max_restarts: 10,
      restart_delay: 3000,
      windowsHide: true,
      env: {
        PYTHONUNBUFFERED: "1",
        PYTHONIOENCODING: "utf-8",
      },
    }
  );
}

module.exports = { apps };
