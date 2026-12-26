// Starts the Django backend for the Playwright suite on http://localhost:8001
// with config.settings.e2e, after resetting and seeding its own database
// (plusops_e2e — never the application database).
//
// E2E_BACKEND=docker (default): runs inside the compose "backend" image with
//   the source mounted; needs `docker compose up -d db` (redis not required).
// E2E_BACKEND=local: runs `python manage.py` directly (used by CI, where
//   PostgreSQL is a service container and DB_* env vars are set).
import { spawn, spawnSync } from "node:child_process";
import { mkdirSync, rmSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, "../../..");
const backendDir = path.join(repoRoot, "backend");
export const mailDir = path.resolve(here, "../.mail");
export const CONTAINER_NAME = "plusops-e2e-backend";

rmSync(mailDir, { recursive: true, force: true });
mkdirSync(mailDir, { recursive: true });

const prepare =
  "python manage.py migrate --noinput -v0 && python manage.py seed_e2e && " +
  "exec python manage.py runserver 0.0.0.0:8001 --noreload";

function run(cmd, args, opts = {}) {
  const child = spawn(cmd, args, { stdio: "inherit", ...opts });
  const stop = () => child.kill("SIGTERM");
  process.on("SIGTERM", stop);
  process.on("SIGINT", stop);
  child.on("exit", (code) => process.exit(code ?? 0));
}

if (process.env.E2E_BACKEND === "local") {
  run("sh", ["-c", prepare], {
    cwd: backendDir,
    env: {
      ...process.env,
      DJANGO_SETTINGS_MODULE: "config.settings.e2e",
      E2E_MAIL_DIR: mailDir,
    },
  });
} else {
  const compose = (args) =>
    spawnSync("docker", ["compose", ...args], { cwd: repoRoot, stdio: "inherit" });
  spawnSync("docker", ["rm", "-f", CONTAINER_NAME], { stdio: "ignore" });
  compose(["up", "-d", "--wait", "db"]);
  // Idempotent: creates the throwaway e2e database when it is missing.
  compose([
    "exec", "-T", "db", "sh", "-c",
    'psql -U "$POSTGRES_USER" -d postgres -tc "select 1 from pg_database where datname=\'plusops_e2e\'" | grep -q 1 || createdb -U "$POSTGRES_USER" plusops_e2e',
  ]);
  run(
    "docker",
    [
      "compose", "run", "--rm", "--no-deps", "-T",
      "--name", CONTAINER_NAME,
      "-p", "8001:8001",
      "-v", `${backendDir}:/app`,
      "-v", `${mailDir}:/e2e-mail`,
      "-e", "DB_NAME=plusops_e2e",
      "-e", "DJANGO_SETTINGS_MODULE=config.settings.e2e",
      "-e", "E2E_MAIL_DIR=/e2e-mail",
      "backend", "sh", "-c", prepare,
    ],
    { cwd: repoRoot },
  );
}
