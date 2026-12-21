import { shouldRun } from "../output/guard.mjs";

export default {
  async scheduled(event, env, ctx) {
    if (!shouldRun(event.scheduledTime)) return;
    console.log("Run local task", new Date(event.scheduledTime).toISOString());
  },
};
