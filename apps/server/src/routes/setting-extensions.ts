import { Hono } from "hono";
import type { Context } from "hono";
import {
  apiErrorSchema,
  settingLimits,
  settingExtensionActionRequestSchema,
  settingExtensionProposeRequestSchema,
  settingExtensionReceiptSchema,
  settingExtensionResourceSchema,
  settingExtensionPathSchema as pathSchema,
  settingExtensionActionPathSchema as actionPathSchema,
} from "@agent4novel/contracts";
import type { ContentfulStatusCode } from "hono/utils/http-status";
import { contractJson, responseUnavailable } from "../contract-response.js";
import { KnownError } from "../errors.js";
import type { WorkStore } from "../store/work-store.js";
import { formatValidationIssues } from "./validation-issues.js";
import { typedJson } from "../rpc-input.js";

const statuses: Record<string, ContentfulStatusCode> = {
  "invalid-input": 400,
  "work-not-found": 404,
  "setting-extension-not-found": 404,
  "setting-extension-base-conflict": 409,
  "setting-extension-request-conflict": 409,
  "setting-extension-stale": 409,
  "setting-extension-chapter-pending": 409,
  "setting-extension-state-conflict": 409,
  "setting-extension-limit": 422,
  "setting-extension-invalid": 422,
};
const invalid = {
  code: "invalid-input",
  message: "invalid setting extension request",
  retryable: false,
};

type Operation = "propose" | "approve" | "cancel";

function extensionError(c: Context, error: unknown) {
  if (error instanceof KnownError && statuses[error.code]) {
    return contractJson(
      c,
      apiErrorSchema,
      { code: error.code, message: error.code, retryable: false },
      statuses[error.code],
    );
  }
  return responseUnavailable(c);
}

async function boundedJson(c: Context) {
  const chunks: Uint8Array[] = [];
  let size = 0;
  const reader = c.req.raw.body?.getReader();
  if (reader) {
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) {
          break;
        }
        size += value.byteLength;
        if (size > settingLimits.bodyBytes) {
          void reader.cancel().catch(() => {});
          return {
            ok: false,
            response: contractJson(
              c,
              apiErrorSchema,
              {
                code: "payload-too-large",
                message: "setting extension body exceeds limit",
                retryable: false,
              },
              413,
            ),
          };
        }
        chunks.push(value);
      }
    } finally {
      reader.releaseLock();
    }
  }
  try {
    return {
      ok: true,
      data: JSON.parse(Buffer.concat(chunks).toString("utf8")),
    };
  } catch {
    return {
      ok: false,
      response: contractJson(c, apiErrorSchema, invalid, 400),
    };
  }
}

function invalidExtension(
  c: Context,
  operation: Operation,
  error: Parameters<typeof formatValidationIssues>[0],
) {
  const logicalLimit =
    operation === "propose" &&
    error.every(
      (issue) => issue.path[0] === "extension" && issue.code === "too_big",
    );
  return contractJson(
    c,
    apiErrorSchema,
    {
      ...invalid,
      ...(logicalLimit
        ? {
            code: "setting-extension-limit",
            message: "setting extension exceeds logical limits",
          }
        : {}),
      ...formatValidationIssues(error),
    },
    logicalLimit ? 422 : 400,
  );
}

function executeExtension(
  store: WorkStore,
  operation: Operation,
  workId: string,
  data: unknown,
) {
  if (operation === "propose") {
    return store.proposeSettingExtension(
      workId,
      settingExtensionProposeRequestSchema.parse(data),
    );
  }
  if (operation === "approve") {
    return store.approveSettingExtension(
      workId,
      settingExtensionActionRequestSchema.parse(data),
    );
  }
  return store.cancelSettingExtension(
    workId,
    settingExtensionActionRequestSchema.parse(data),
  );
}

function actionPathFor(c: Context, operation: Operation) {
  if (operation === "propose") {
    return null;
  }
  return actionPathSchema.safeParse({
    workId: c.req.param("id"),
    requestId: c.req.param("requestId"),
  });
}

function schemaForOperation(operation: Operation) {
  if (operation === "propose") {
    return settingExtensionProposeRequestSchema;
  }
  return settingExtensionActionRequestSchema;
}

async function postExtension(
  c: Context,
  store: WorkStore,
  operation: Operation,
) {
  const workId = c.req.param("id")!;
  const actionPath = actionPathFor(c, operation);
  if (actionPath && !actionPath.success) {
    return contractJson(c, apiErrorSchema, invalid, 400);
  }
  const body = await boundedJson(c);
  if (!body.ok) {
    return body.response;
  }
  const schema = schemaForOperation(operation);
  const parsed = schema.safeParse(body.data);
  if (!parsed.success) {
    return invalidExtension(c, operation, parsed.error.issues);
  }
  if (actionPath && actionPath.data.requestId !== parsed.data.requestId) {
    return contractJson(c, apiErrorSchema, invalid, 400);
  }
  try {
    const receipt = executeExtension(store, operation, workId, parsed.data);
    return contractJson(
      c,
      settingExtensionReceiptSchema,
      receipt,
      operation === "propose" ? 201 : 200,
    );
  } catch (error) {
    return extensionError(c, error);
  }
}

export function settingExtensionRoutes(store: WorkStore) {
  const app = new Hono();
  app.onError((_error, c) => responseUnavailable(c));
  return app
    .get("/api/works/:id/setting-extensions/:requestId", (c) => {
      const path = pathSchema.safeParse({
        workId: c.req.param("id"),
        requestId: c.req.param("requestId"),
      });
      if (!path.success) {
        return contractJson(c, apiErrorSchema, invalid, 400);
      }
      try {
        return contractJson(
          c,
          settingExtensionResourceSchema,
          store.getSettingExtension(path.data.workId, path.data.requestId),
        );
      } catch (error) {
        return extensionError(c, error);
      }
    })
    .post(
      "/api/works/:id/setting-extensions",
      typedJson(settingExtensionProposeRequestSchema),
      (c) => postExtension(c, store, "propose"),
    )
    .post(
      "/api/works/:id/setting-extensions/:requestId/approve",
      typedJson(settingExtensionActionRequestSchema),
      (c) => postExtension(c, store, "approve"),
    )
    .post(
      "/api/works/:id/setting-extensions/:requestId/cancel",
      typedJson(settingExtensionActionRequestSchema),
      (c) => postExtension(c, store, "cancel"),
    );
}
