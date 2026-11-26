import { Hono } from "hono";
import type { Context } from "hono";
import { bodyLimit } from "hono/body-limit";
import { z } from "zod";
import {
  badExampleLimits,
  badExampleQuerySchema,
  badExampleRequestSchema,
  badExampleSchema,
  badExamplePageSchema,
} from "@agent4novel/contracts";
import type { BadExampleRepository } from "../bad-examples/repository.js";
import { KnownError } from "../errors.js";
import { contractJson, responseUnavailable } from "../contract-response.js";
import { typedJson, typedQuery } from "../rpc-input.js";

function badExampleError(c: Context, error: unknown) {
  if (!(error instanceof KnownError)) {
    return responseUnavailable(c);
  }
  let status: 400 | 404 | 409 = 400;
  if (error.code === "version-conflict") {
    status = 409;
  } else if (["work-not-found", "bad-example-not-found"].includes(error.code)) {
    status = 404;
  }
  return c.json(
    { code: error.code, message: error.message, retryable: false },
    status,
  );
}

async function badExampleBody(c: Context) {
  try {
    return JSON.parse(
      new TextDecoder("utf-8", { fatal: true }).decode(
        await c.req.arrayBuffer(),
      ),
    ) as Parameters<BadExampleRepository["markBadExample"]>[1];
  } catch {
    throw new KnownError("bad-example-invalid", "invalid selection request");
  }
}

function badExampleQuery(c: Context) {
  const params = new URL(c.req.url).searchParams;
  const values: Record<string, number> = {};
  for (const [key, value] of params) {
    if (
      !["chapter", "after"].includes(key) ||
      params.getAll(key).length !== 1 ||
      !/^[1-9][0-9]*$/.test(value)
    ) {
      throw new KnownError("bad-example-invalid", "invalid selection query");
    }
    values[key] = Number(value);
  }
  const query = badExampleQuerySchema.safeParse(values);
  if (!query.success) {
    throw new KnownError("bad-example-invalid", "invalid selection query");
  }
  return query.data;
}

const badExampleQueryInputSchema = z
  .object({ chapter: z.string().optional(), after: z.string().optional() })
  .strict();

export function badExampleRoutes(repository: BadExampleRepository) {
  const app = new Hono();
  const base = "/api/works/:id/bad-examples";
  app.use(
    base,
    bodyLimit({
      maxSize: badExampleLimits.requestBytes,
      onError: (c) =>
        c.json(
          {
            code: "payload-too-large",
            message: "selection request exceeds byte limit",
            retryable: false,
          },
          413,
        ),
    }),
  );
  app.onError((error, c) => badExampleError(c, error));
  return app
    .post(base, typedJson(badExampleRequestSchema), async (c) => {
      const input = await badExampleBody(c);
      return contractJson(
        c,
        badExampleSchema,
        repository.markBadExample(c.req.param("id"), input),
      );
    })
    .get(base, typedQuery(badExampleQueryInputSchema), (c) => {
      const query = badExampleQuery(c);
      return contractJson(
        c,
        badExamplePageSchema,
        repository.listBadExamples(c.req.param("id"), query),
      );
    })
    .get(`${base}/:sampleId`, (c) => {
      const record = repository.getBadExample(
        c.req.param("id"),
        c.req.param("sampleId"),
      );
      if (!record) {
        throw new KnownError("bad-example-not-found", "bad example not found");
      }
      return contractJson(c, badExampleSchema, record);
    });
}
