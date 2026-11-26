import { Hono } from "hono";
import { settingExtensionRoutes } from "./routes/setting-extensions.js";
import { worksRoutes } from "./routes/works.js";
import type { Pipeline } from "./pipeline/pipeline.js";
import type { WorkStore } from "./store/work-store.js";
import {
  appConfigSchema,
  healthSchema,
  type AppConfig,
} from "@agent4novel/contracts";
import { contractJson, responseUnavailable } from "./contract-response.js";
import { staticWeb } from "./runtime/static-web.js";
import { authorConfigRoutes } from "./routes/author-config.js";
import type { AuthorConfigService } from "./config/author-config-service.js";
import { badExampleRoutes } from "./routes/bad-examples.js";
import type { BadExampleRepository } from "./bad-examples/repository.js";

// demo = 无 LLM key 的演示模式
export type AppMeta = AppConfig;

export type AppDeps = {
  store: WorkStore;
  pipeline: Pipeline;
  meta: AppMeta;
  webRoot?: string;
  authorConfig?: AuthorConfigService;
  badExamples?: BadExampleRepository;
};

export function createApp(deps: AppDeps) {
  const app = new Hono();
  app.onError((_error, c) => responseUnavailable(c));
  app.notFound((c) =>
    c.json(
      { code: "not-found", message: "route not found", retryable: false },
      404,
    ),
  );
  const api = app
    .get("/api/config", (c) => contractJson(c, appConfigSchema, deps.meta))
    .get("/api/health", (c) => contractJson(c, healthSchema, { status: "ok" }))
    .route("/", worksRoutes(deps))
    .route("/", settingExtensionRoutes(deps.store));
  const withAuthorConfig = deps.authorConfig
    ? api.route("/", authorConfigRoutes(deps.authorConfig))
    : api;
  const withBadExamples = deps.badExamples
    ? withAuthorConfig.route("/", badExampleRoutes(deps.badExamples))
    : withAuthorConfig;
  if (deps.webRoot) {
    app.use("*", staticWeb(deps.webRoot));
  }
  return withBadExamples;
}
