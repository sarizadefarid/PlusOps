import { spawnSync } from "node:child_process";

// `docker compose run` can leave its container behind when the client is
// killed; remove it so the next run can bind port 8001 again.
export default function globalTeardown() {
  if (process.env.E2E_BACKEND !== "local") {
    spawnSync("docker", ["rm", "-f", "plusops-e2e-backend"], { stdio: "ignore" });
  }
}
