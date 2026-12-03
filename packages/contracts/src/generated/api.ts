/* Generated from packages/contracts/openapi.json by scripts/generate-ts-types.mjs. Do not edit by hand. */
export type JsonValue = string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue }

export interface components {
  schemas: {
  "advanceOutcomeDtoSchema": {
    "kind": "advanced"
    "stepId": string
    "state": {
    "workId": string
    "stage": "ready" | "blocked" | "awaiting-approval" | "complete"
    "nextStepId": JsonValue
    "pendingGate"?: {
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
  }
  }
    "beatCommand"?: {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "beat"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
    "proseCommand"?: {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "prose"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
    "humanStatus"?: "pending" | "approved"
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
    "telemetry": Array<{
    "requestId"?: string
    "chapter"?: number
    "stepId": string
    "attemptId": string
    "model": string
    "ok": boolean
    "latencyMs": number
    "inputTokens"?: number
    "outputTokens"?: number
    "finishReason"?: string
    "error"?: string
    "generation"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "promptChars": number
    "promptHash": string
    "systemHash": string
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }>
  } | {
    "kind": "awaiting-approval"
    "state": {
    "workId": string
    "stage": "ready" | "blocked" | "awaiting-approval" | "complete"
    "nextStepId": JsonValue
    "pendingGate"?: {
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
  }
  }
    "telemetry": Array<{
    "requestId"?: string
    "chapter"?: number
    "stepId": string
    "attemptId": string
    "model": string
    "ok": boolean
    "latencyMs": number
    "inputTokens"?: number
    "outputTokens"?: number
    "finishReason"?: string
    "error"?: string
    "generation"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "promptChars": number
    "promptHash": string
    "systemHash": string
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }>
  } | {
    "kind": "complete"
    "state": {
    "workId": string
    "stage": "ready" | "blocked" | "awaiting-approval" | "complete"
    "nextStepId": JsonValue
    "pendingGate"?: {
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
  }
  }
    "telemetry": Array<{
    "requestId"?: string
    "chapter"?: number
    "stepId": string
    "attemptId": string
    "model": string
    "ok": boolean
    "latencyMs": number
    "inputTokens"?: number
    "outputTokens"?: number
    "finishReason"?: string
    "error"?: string
    "generation"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "promptChars": number
    "promptHash": string
    "systemHash": string
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }>
  } | {
    "kind": "failed"
    "stepId": string
    "code": string
    "retryable": boolean
    "attemptId"?: string
    "state": {
    "workId": string
    "stage": "ready" | "blocked" | "awaiting-approval" | "complete"
    "nextStepId": JsonValue
    "pendingGate"?: {
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
  }
  }
    "beatCommand"?: {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "beat"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
    "proseCommand"?: {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "prose"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
    "humanStatus"?: "pending" | "approved"
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
    "inputBudget"?: {
    "limit": number
    "actualLength": number
    "systemChars": number
    "outlineChars": number
    "settingChars": number
    "previousChapterChars"?: number
    "draftChars": number
    "instructionsChars": number
  } | {
    "limit": number
    "actualLength": number
    "systemChars": number
    "beatChars": number
    "settingChars": number
    "previousChapterChars"?: number
    "draftChars": number
    "instructionsChars": number
  }
    "telemetry": Array<{
    "requestId"?: string
    "chapter"?: number
    "stepId": string
    "attemptId": string
    "model": string
    "ok": boolean
    "latencyMs": number
    "inputTokens"?: number
    "outputTokens"?: number
    "finishReason"?: string
    "error"?: string
    "generation"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "promptChars": number
    "promptHash": string
    "systemHash": string
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }>
  }
  "advanceOutcomeSchema": {
    "kind": "advanced"
    "stepId": string
    "state": {
    "workId": string
    "stage": "ready" | "blocked" | "awaiting-approval" | "complete"
    "nextStepId": JsonValue
    "pendingGate"?: {
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
  }
  }
    "beatCommand"?: {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "beat"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
    "proseCommand"?: {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "prose"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
    "humanStatus"?: "pending" | "approved"
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
  } | {
    "kind": "awaiting-approval"
    "state": {
    "workId": string
    "stage": "ready" | "blocked" | "awaiting-approval" | "complete"
    "nextStepId": JsonValue
    "pendingGate"?: {
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
  }
  }
  } | {
    "kind": "complete"
    "state": {
    "workId": string
    "stage": "ready" | "blocked" | "awaiting-approval" | "complete"
    "nextStepId": JsonValue
    "pendingGate"?: {
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
  }
  }
  } | {
    "kind": "failed"
    "stepId": string
    "code": string
    "retryable": boolean
    "attemptId"?: string
    "state": {
    "workId": string
    "stage": "ready" | "blocked" | "awaiting-approval" | "complete"
    "nextStepId": JsonValue
    "pendingGate"?: {
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
  }
  }
    "beatCommand"?: {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "beat"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
    "proseCommand"?: {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "prose"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
    "humanStatus"?: "pending" | "approved"
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
    "inputBudget"?: {
    "limit": number
    "actualLength": number
    "systemChars": number
    "outlineChars": number
    "settingChars": number
    "previousChapterChars"?: number
    "draftChars": number
    "instructionsChars": number
  } | {
    "limit": number
    "actualLength": number
    "systemChars": number
    "beatChars": number
    "settingChars": number
    "previousChapterChars"?: number
    "draftChars": number
    "instructionsChars": number
  }
  }
  "agentConfigSchema": {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPrompt"?: string
    "skills"?: Array<string>
    "tools"?: Array<string>
    "directionCount"?: number
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }
  "agentFileReadSchema": {
    "file": {
    "id": string
    "workId": string
    "kind": "prompt" | "skill"
    "name": string
    "description": string
    "sha256": string
    "byteLength": number
    "createdAt": string
  }
    "text": string
  }
  "agentFileSchema": {
    "id": string
    "workId": string
    "kind": "prompt" | "skill"
    "name": string
    "description": string
    "sha256": string
    "byteLength": number
    "createdAt": string
  }
  "agentFileUploadSchema": {
    "requestId": string
    "kind": "prompt" | "skill"
    "text": string
  }
  "apiErrorSchema": {
    "code": string
    "retryable": boolean
    "attemptId"?: string
    "message": string
    "issues"?: Array<{
    "path": Array<JsonValue>
    "code": string
    "message": string
  }>
    "issueCount"?: number
    "issuesTruncated"?: boolean
  }
  "appConfigSchema": {
    "demo": boolean
  }
  "approveRequestSchema": {
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
  }
  "artifactEnvelopeSchema": {
    "id": string
    "workId": string
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "version": number
    "content": string | number | boolean | null | Array<JsonValue> | {
    [key: string]: JsonValue
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
  "artifactInputSchema": {
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }
  "artifactRefSchema": {
    "artifactId": string
    "version": number
  }
  "artifactSchema": {
    "id": string
    "workId": string
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "version": number
    "content": string | number | boolean | null | Array<JsonValue> | {
    [key: string]: JsonValue
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
  "authorConfigDocumentSchema": {
    "preferences": {
    "style"?: string
    "genre"?: string
    "payoff"?: string
  }
    "defaults": {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "steps": {
    "caption"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "creative"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "outline"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "setting"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "beat"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "prose"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
  }
  }
  "authorConfigReceiptSchema": {
    "workId": string
    "requestId": string
    "revision": number
    "document": {
    "preferences": {
    "style"?: string
    "genre"?: string
    "payoff"?: string
  }
    "defaults": {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "steps": {
    "caption"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "creative"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "outline"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "setting"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "beat"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "prose"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
  }
  }
  }
  "authorConfigSaveSchema": {
    "requestId": string
    "expectedRevision": number
    "document": {
    "preferences": {
    "style"?: string
    "genre"?: string
    "payoff"?: string
  }
    "defaults": {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "steps": {
    "caption"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "creative"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "outline"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "setting"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "beat"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "prose"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
  }
  }
  }
  "authorConfigViewSchema": {
    "workId": string
    "revision": number
    "document": {
    "preferences": {
    "style"?: string
    "genre"?: string
    "payoff"?: string
  }
    "defaults": {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "steps": {
    "caption"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "creative"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "outline"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "setting"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "beat"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
    "prose"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
  }
  }
    "files": Array<{
    "id": string
    "workId": string
    "kind": "prompt" | "skill"
    "name": string
    "description": string
    "sha256": string
    "byteLength": number
    "createdAt": string
  }>
    "effective": Array<{
    "id": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "model": string
    "provider": "deepseek" | "longcat" | "kimi"
    "configured": boolean
    "executionMode": "demo" | "live"
    "generation": {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "appliedPreferences": {
    "style"?: string
    "genre"?: string
    "payoff"?: string
  }
    "systemPrompt": {
    "id": string
    "workId": string
    "kind": "prompt" | "skill"
    "name": string
    "description": string
    "sha256": string
    "byteLength": number
    "createdAt": string
  } | null
    "skills": Array<{
    "id": string
    "workId": string
    "kind": "prompt" | "skill"
    "name": string
    "description": string
    "sha256": string
    "byteLength": number
    "createdAt": string
  }>
    "tools": Array<never>
    "directionCount": number
  }>
  }
  "authorPreferencesSchema": {
    "style"?: string
    "genre"?: string
    "payoff"?: string
  }
  "authorStepConfigSchema": {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPromptRef"?: string | null
    "skills"?: Array<string>
    "tools"?: Array<never>
    "directionCount"?: number
  }
  "authorStepIdSchema": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
  "badExamplePageSchema": {
    "workId": string
    "chapter"?: number
    "after"?: number
    "items": Array<{
    "id": string
    "workId": string
    "chapter": number
    "sourceArtifactId": string
    "sourceVersion": number
    "sourceHash": string
    "start": number
    "end": number
    "text": string
    "note": string
    "createdAt": string
  }>
    "nextCursor"?: number
  }
  "badExampleQuerySchema": {
    "chapter"?: number
    "after"?: number
  }
  "badExampleRequestSchema": {
    "requestId": string
    "chapter": number
    "sourceArtifactId": string
    "sourceVersion": number
    "sourceHash": string
    "start": number
    "end": number
    "text": string
    "note"?: string
  }
  "badExampleSchema": {
    "id": string
    "workId": string
    "chapter": number
    "sourceArtifactId": string
    "sourceVersion": number
    "sourceHash": string
    "start": number
    "end": number
    "text": string
    "note": string
    "createdAt": string
  }
  "beatApproveRequestSchema": {
    "chapter": number
    "expectedArtifactId": string
    "expectedHeadVersion": number
    "content": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
    "ending": string
  }
  }
  "beatArtifactSchema": {
    "id": string
    "workId": string
    "kind": "beat"
    "chapter": number
    "version": number
    "content": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "ending": string
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
  "beatCommandErrorSchema": {
    "code": string
    "retryable": boolean
    "attemptId"?: string
    "message": string
    "issues"?: Array<{
    "path": Array<JsonValue>
    "code": string
    "message": string
  }>
    "issueCount"?: number
    "issuesTruncated"?: boolean
    "command": {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "beat"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
    "telemetry"?: Array<{
    "requestId"?: string
    "chapter"?: number
    "stepId": string
    "attemptId": string
    "model": string
    "ok": boolean
    "latencyMs": number
    "inputTokens"?: number
    "outputTokens"?: number
    "finishReason"?: string
    "error"?: string
    "generation"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "promptChars": number
    "promptHash": string
    "systemHash": string
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }>
    "workflow"?: {
    "workflowState": "ready-to-generate" | "awaiting-selection" | "awaiting-outline-review" | "outline-approved" | "awaiting-setting-review" | "setting-approved" | "awaiting-beat-review" | "beat-approved" | "awaiting-prose-review" | "prose-approved" | "failed"
    "nextStepId": JsonValue
    "allowedActions": Array<string>
  }
    "inputBudget"?: {
    "limit": number
    "actualLength": number
    "systemChars": number
    "outlineChars": number
    "settingChars": number
    "previousChapterChars"?: number
    "draftChars": number
    "instructionsChars": number
  }
  }
  "beatCommandObservationSchema": {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "beat"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
  "beatCommandResponseSchema": {
    "artifact": {
    "id": string
    "workId": string
    "kind": "beat"
    "chapter": number
    "version": number
    "content": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "ending": string
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
    "comparison"?: {
    "original": {
    "id": string
    "workId": string
    "kind": "beat"
    "chapter": number
    "version": number
    "content": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "ending": string
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
    "candidate": {
    "id": string
    "workId": string
    "kind": "beat"
    "chapter": number
    "version": number
    "content": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "ending": string
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
  }
    "command": {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "beat"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
    "workflow": {
    "workflowState": "ready-to-generate" | "awaiting-selection" | "awaiting-outline-review" | "outline-approved" | "awaiting-setting-review" | "setting-approved" | "awaiting-beat-review" | "beat-approved" | "awaiting-prose-review" | "prose-approved" | "failed"
    "nextStepId": JsonValue
    "allowedActions": Array<string>
  }
    "telemetry": Array<{
    "requestId"?: string
    "chapter"?: number
    "stepId": string
    "attemptId": string
    "model": string
    "ok": boolean
    "latencyMs": number
    "inputTokens"?: number
    "outputTokens"?: number
    "finishReason"?: string
    "error"?: string
    "generation"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "promptChars": number
    "promptHash": string
    "systemHash": string
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }>
  }
  "beatContentSchema": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "ending": string
  }
  "beatDraftSchema": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "title": string
    "content": string
  }>
    "ending": string
  }
  "beatEditDraftSchema": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
    "ending": string
  }
  "beatHeadSchema": {
    "artifactId": string
    "version": number
  }
  "beatInputBudgetSchema": {
    "limit": number
    "actualLength": number
    "systemChars": number
    "outlineChars": number
    "settingChars": number
    "previousChapterChars"?: number
    "draftChars": number
    "instructionsChars": number
  }
  "beatOperationSchema": "generate-beat" | "regenerate-beat" | "approve-beat"
  "beatRegenerateRequestSchema": {
    "chapter": number
    "expectedArtifactId": string
    "expectedHeadVersion": number
    "content": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
    "ending": string
  }
    "instructions": string
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
  }
  "beatRequestHeadSchema": {
    "chapter": number
    "expectedArtifactId": string
    "expectedHeadVersion": number
  }
  "beatReviewDraftSchema": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
    "ending": string
  }
  "beatTargetSchema": {
    "workId": string
    "kind": "beat"
    "chapter": number
  }
  "beatVariantComparisonSchema": {
    "original": {
    "id": string
    "workId": string
    "kind": "beat"
    "chapter": number
    "version": number
    "content": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "ending": string
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
    "candidate": {
    "id": string
    "workId": string
    "kind": "beat"
    "chapter": number
    "version": number
    "content": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "ending": string
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
  }
  "beatVariantSelectionReceiptSchema": {
    "operation": "select-beat-variant"
    "workId": string
    "chapter": number
    "expectedHead": {
    "artifactId": string
    "version": number
  }
    "originalHead": {
    "artifactId": string
    "version": number
  }
    "choice": "new" | "original"
    "writeOutcome": "committed" | "not-committed"
    "resultHead": {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  }
  "beatVariantSelectionRequestSchema": {
    "chapter": number
    "expectedArtifactId": string
    "expectedHeadVersion": number
    "originalArtifactId": string
    "originalVersion": number
    "originalContent": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "ending": string
  }
    "choice": "new" | "original"
  }
  "beatVariantSelectionResponseSchema": {
    "artifact": {
    "id": string
    "workId": string
    "kind": "beat"
    "chapter": number
    "version": number
    "content": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "ending": string
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
    "comparison": {
    "original": {
    "id": string
    "workId": string
    "kind": "beat"
    "chapter": number
    "version": number
    "content": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "ending": string
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
    "candidate": {
    "id": string
    "workId": string
    "kind": "beat"
    "chapter": number
    "version": number
    "content": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "ending": string
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
  }
    "choice": "new" | "original"
    "selection": {
    "operation": "select-beat-variant"
    "workId": string
    "chapter": number
    "expectedHead": {
    "artifactId": string
    "version": number
  }
    "originalHead": {
    "artifactId": string
    "version": number
  }
    "choice": "new" | "original"
    "writeOutcome": "committed" | "not-committed"
    "resultHead": {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  }
  }
  "beatWorkflowSchema": {
    "workflowState": "ready-to-generate" | "awaiting-selection" | "awaiting-outline-review" | "outline-approved" | "awaiting-setting-review" | "setting-approved" | "awaiting-beat-review" | "beat-approved" | "awaiting-prose-review" | "prose-approved" | "failed"
    "nextStepId": JsonValue
    "allowedActions": Array<string>
  }
  "captionContentSchema": {
    "inputStage": "脑洞" | "设定" | "主线" | "模板"
    "summary": string
    "elements": Array<{
    "kind": string
    "content": string
  }>
    "gaps": Array<string>
  }
  "captionElementSchema": {
    "kind": string
    "content": string
  }
  "chapterRegenerationBindingSchema": {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
  "chapterSummarySchema": {
    "chapter": number
    "title": string
    "beatStatus": "pending" | "approved" | null
    "proseStatus": "pending" | "approved" | null
    "allowedActions": Array<string>
    "needsContinuityReview": boolean
  }
  "characterHintSchema": {
    "title": string
    "content": string
  }
  "commandSummarySchema": {
    "command": {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "beat"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  } | {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "prose"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
    "humanStatus"?: "pending" | "approved"
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
    "code": string
    "recordedAt": string
  }
  "creativeContentSchema": {
    "directions": Array<{
    "directionId": string
    "title": string
    "hook": string
    "tags": Array<string>
    "synopsis": string
    "characters": Array<{
    "title": string
    "content": string
  }>
    "setting": Array<{
    "title": string
    "content": string
  }>
    "payoffs": Array<string>
    "outline": Array<{
    "title": string
    "content": string
  }>
  }>
  }
  "creativeDraftRequestSchema": {
    "content": {
    "directions": Array<{
    "directionId": string
    "title": string
    "hook": string
    "tags": Array<string>
    "synopsis": string
    "characters": Array<{
    "title": string
    "content": string
  }>
    "setting": Array<{
    "title": string
    "content": string
  }>
    "payoffs": Array<string>
    "outline": Array<{
    "title": string
    "content": string
  }>
  }>
  }
    "expectedHeadVersion": number
  }
  "creativePackSchema": {
    "directionId": string
    "title": string
    "hook": string
    "tags": Array<string>
    "synopsis": string
    "characters": Array<{
    "title": string
    "content": string
  }>
    "setting": Array<{
    "title": string
    "content": string
  }>
    "payoffs": Array<string>
    "outline": Array<{
    "title": string
    "content": string
  }>
  }
  "creativeRegenerateRequestSchema": {
    "expectedArtifactId": string | null
    "expectedHeadVersion": number | null
    "instructions": string
  }
  "diagnosticQuerySchema": {
    "requestId"?: string
    "attemptId"?: string
  }
  "diagnosticResponseSchema": {
    "workId": string
    "telemetry": Array<{
    "requestId"?: string
    "chapter"?: number
    "stepId": string
    "attemptId": string
    "model": string
    "ok": boolean
    "latencyMs": number
    "inputTokens"?: number
    "outputTokens"?: number
    "finishReason"?: string
    "error"?: string
    "generation"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "promptChars": number
    "promptHash": string
    "systemHash": string
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }>
    "commands": Array<{
    "command": {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "beat"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  } | {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "prose"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
    "humanStatus"?: "pending" | "approved"
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
    "code": string
    "recordedAt": string
  }>
    "window": {
    "processInstanceId": string
    "retention": "process-memory"
    "llm": {
    "capacity": 1000
    "oldestSeq": number | null
    "latestSeq": number | null
    "truncated": boolean
  }
    "commands": {
    "capacity": 1000
    "oldestSeq": number | null
    "latestSeq": number | null
    "truncated": boolean
  }
  }
  }
  "effectiveAuthorStepSchema": {
    "id": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "model": string
    "provider": "deepseek" | "longcat" | "kimi"
    "configured": boolean
    "executionMode": "demo" | "live"
    "generation": {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "appliedPreferences": {
    "style"?: string
    "genre"?: string
    "payoff"?: string
  }
    "systemPrompt": {
    "id": string
    "workId": string
    "kind": "prompt" | "skill"
    "name": string
    "description": string
    "sha256": string
    "byteLength": number
    "createdAt": string
  } | null
    "skills": Array<{
    "id": string
    "workId": string
    "kind": "prompt" | "skill"
    "name": string
    "description": string
    "sha256": string
    "byteLength": number
    "createdAt": string
  }>
    "tools": Array<never>
    "directionCount": number
  }
  "gateRefSchema": {
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
  }
  "generationParametersSchema": {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
  "healthSchema": {
    "status": "ok"
  }
  "historicalArtifactRequestSchema": {
    "kind": "beat" | "prose"
    "chapter": number
    "version": number
    "artifactId": string
  }
  "httpErrorSchema": {
    "code": string
    "retryable": boolean
    "attemptId"?: string
    "message": string
    "issues"?: Array<{
    "path": Array<JsonValue>
    "code": string
    "message": string
  }>
    "issueCount"?: number
    "issuesTruncated"?: boolean
    "command": {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "beat"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-beat" | "regenerate-beat" | "approve-beat"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
    "telemetry"?: Array<{
    "requestId"?: string
    "chapter"?: number
    "stepId": string
    "attemptId": string
    "model": string
    "ok": boolean
    "latencyMs": number
    "inputTokens"?: number
    "outputTokens"?: number
    "finishReason"?: string
    "error"?: string
    "generation"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "promptChars": number
    "promptHash": string
    "systemHash": string
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }>
    "workflow"?: {
    "workflowState": "ready-to-generate" | "awaiting-selection" | "awaiting-outline-review" | "outline-approved" | "awaiting-setting-review" | "setting-approved" | "awaiting-beat-review" | "beat-approved" | "awaiting-prose-review" | "prose-approved" | "failed"
    "nextStepId": JsonValue
    "allowedActions": Array<string>
  }
    "inputBudget"?: {
    "limit": number
    "actualLength": number
    "systemChars": number
    "outlineChars": number
    "settingChars": number
    "previousChapterChars"?: number
    "draftChars": number
    "instructionsChars": number
  }
  } | {
    "code": string
    "retryable": boolean
    "attemptId"?: string
    "message": string
    "issues"?: Array<{
    "path": Array<JsonValue>
    "code": string
    "message": string
  }>
    "issueCount"?: number
    "issuesTruncated"?: boolean
    "command": {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "prose"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
    "humanStatus"?: "pending" | "approved"
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
    "telemetry"?: Array<{
    "requestId"?: string
    "chapter"?: number
    "stepId": string
    "attemptId": string
    "model": string
    "ok": boolean
    "latencyMs": number
    "inputTokens"?: number
    "outputTokens"?: number
    "finishReason"?: string
    "error"?: string
    "generation"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "promptChars": number
    "promptHash": string
    "systemHash": string
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }>
    "workflow"?: {
    "workflowState": "ready-to-generate" | "awaiting-selection" | "awaiting-outline-review" | "outline-approved" | "awaiting-setting-review" | "setting-approved" | "awaiting-beat-review" | "beat-approved" | "awaiting-prose-review" | "prose-approved" | "failed"
    "nextStepId": JsonValue
    "allowedActions": Array<string>
  }
    "inputBudget"?: {
    "limit": number
    "actualLength": number
    "systemChars": number
    "beatChars": number
    "settingChars": number
    "previousChapterChars"?: number
    "draftChars": number
    "instructionsChars": number
  }
  } | {
    "code": string
    "retryable": boolean
    "attemptId"?: string
    "message": string
    "issues"?: Array<{
    "path": Array<JsonValue>
    "code": string
    "message": string
  }>
    "issueCount"?: number
    "issuesTruncated"?: boolean
  }
  "jsonValueSchema": string | number | boolean | null | Array<JsonValue> | {
    [key: string]: JsonValue
  }
  "llmTelemetrySchema": {
    "requestId"?: string
    "chapter"?: number
    "stepId": string
    "attemptId": string
    "model": string
    "ok": boolean
    "latencyMs": number
    "inputTokens"?: number
    "outputTokens"?: number
    "finishReason"?: string
    "error"?: string
    "generation"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "promptChars": number
    "promptHash": string
    "systemHash": string
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }
  "modelIdSchema": string
  "outlineApprovalRequestSchema": {
    "expectedArtifactId": string
    "expectedHeadVersion": number
  }
  "outlineApprovalResponseSchema": {
    "id": string
    "workId": string
    "kind": "outline"
    "chapter"?: never
    "version": number
    "content": {
    "arcs": Array<{
    "arcId": string
    "title": string
    "conflict": string
    "development": string
    "resolution": string
    "segments": Array<{
    "segmentId": string
    "title": string
    "summary": string
    "outcome": string
  }>
  }>
  }
    "humanStatus": "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
  "outlineArcSchema": {
    "arcId": string
    "title": string
    "conflict": string
    "development": string
    "resolution": string
    "segments": Array<{
    "segmentId": string
    "title": string
    "summary": string
    "outcome": string
  }>
  }
  "outlineContentSchema": {
    "arcs": Array<{
    "arcId": string
    "title": string
    "conflict": string
    "development": string
    "resolution": string
    "segments": Array<{
    "segmentId": string
    "title": string
    "summary": string
    "outcome": string
  }>
  }>
  }
  "outlineDraftRequestSchema": {
    "content": {
    "arcs": Array<{
    "title": string
    "conflict": string
    "development": string
    "resolution": string
    "arcId"?: string
    "segments": Array<{
    "title": string
    "summary": string
    "outcome": string
    "segmentId"?: string
  }>
  }>
  }
    "expectedHeadVersion": number
  }
  "outlineDraftSchema": {
    "arcs": Array<{
    "title": string
    "conflict": string
    "development": string
    "resolution": string
    "arcId"?: string
    "segments": Array<{
    "title": string
    "summary": string
    "outcome": string
    "segmentId"?: string
  }>
  }>
  }
  "outlineHintSchema": {
    "title": string
    "content": string
  }
  "outlineSegmentSchema": {
    "segmentId": string
    "title": string
    "summary": string
    "outcome": string
  }
  "pipelineStateSchema": {
    "workId": string
    "stage": "ready" | "blocked" | "awaiting-approval" | "complete"
    "nextStepId": JsonValue
    "pendingGate"?: {
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
  }
  }
  "proseApproveRequestSchema": {
    "chapter": number
    "expectedArtifactId": string
    "expectedHeadVersion": number
    "content": {
    "text": string
  }
  }
  "proseArtifactSchema": {
    "id": string
    "workId": string
    "kind": "prose"
    "chapter": number
    "version": number
    "content": {
    "text": string
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
  "proseCommandErrorSchema": {
    "code": string
    "retryable": boolean
    "attemptId"?: string
    "message": string
    "issues"?: Array<{
    "path": Array<JsonValue>
    "code": string
    "message": string
  }>
    "issueCount"?: number
    "issuesTruncated"?: boolean
    "command": {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "prose"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
    "humanStatus"?: "pending" | "approved"
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
    "telemetry"?: Array<{
    "requestId"?: string
    "chapter"?: number
    "stepId": string
    "attemptId": string
    "model": string
    "ok": boolean
    "latencyMs": number
    "inputTokens"?: number
    "outputTokens"?: number
    "finishReason"?: string
    "error"?: string
    "generation"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "promptChars": number
    "promptHash": string
    "systemHash": string
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }>
    "workflow"?: {
    "workflowState": "ready-to-generate" | "awaiting-selection" | "awaiting-outline-review" | "outline-approved" | "awaiting-setting-review" | "setting-approved" | "awaiting-beat-review" | "beat-approved" | "awaiting-prose-review" | "prose-approved" | "failed"
    "nextStepId": JsonValue
    "allowedActions": Array<string>
  }
    "inputBudget"?: {
    "limit": number
    "actualLength": number
    "systemChars": number
    "beatChars": number
    "settingChars": number
    "previousChapterChars"?: number
    "draftChars": number
    "instructionsChars": number
  }
  }
  "proseCommandObservationSchema": {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "prose"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
    "humanStatus"?: "pending" | "approved"
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
  "proseCommandResponseSchema": {
    "artifact": {
    "id": string
    "workId": string
    "kind": "prose"
    "chapter": number
    "version": number
    "content": {
    "text": string
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
    "command": {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "execution-result"
    "target": {
    "workId": string
    "kind": "prose"
    "chapter": number
  }
    "expectedHead": {
    "artifactId": string
    "version": number
    "humanStatus"?: "pending" | "approved"
  } | null
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"
    "attemptIds": Array<string>
    "resultHead"?: {
    "artifactId": string
    "version": number
    "humanStatus": "pending" | "approved"
  }
  } | {
    "requestId": string
    "operation": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
    "executionMode": "demo" | "live"
    "latencyMs": number
    "kind": "request-rejected"
    "writeOutcome": "not-committed"
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
    "failureStage": "request"
    "attemptIds": Array<string>
  }
    "workflow": {
    "workflowState": "ready-to-generate" | "awaiting-selection" | "awaiting-outline-review" | "outline-approved" | "awaiting-setting-review" | "setting-approved" | "awaiting-beat-review" | "beat-approved" | "awaiting-prose-review" | "prose-approved" | "failed"
    "nextStepId": JsonValue
    "allowedActions": Array<string>
  }
    "telemetry": Array<{
    "requestId"?: string
    "chapter"?: number
    "stepId": string
    "attemptId": string
    "model": string
    "ok": boolean
    "latencyMs": number
    "inputTokens"?: number
    "outputTokens"?: number
    "finishReason"?: string
    "error"?: string
    "generation"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "promptChars": number
    "promptHash": string
    "systemHash": string
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }>
  }
  "proseContentSchema": {
    "text": string
  }
  "proseEditDraftSchema": {
    "text": string
  }
  "proseHeadSchema": {
    "artifactId": string
    "version": number
    "humanStatus"?: "pending" | "approved"
  }
  "proseInputBudgetSchema": {
    "limit": number
    "actualLength": number
    "systemChars": number
    "beatChars": number
    "settingChars": number
    "previousChapterChars"?: number
    "draftChars": number
    "instructionsChars": number
  }
  "proseOperationSchema": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
  "proseRegenerateRequestSchema": {
    "chapter": number
    "expectedArtifactId": string
    "expectedHeadVersion": number
    "content": {
    "text": string
  }
    "instructions": string
    "regeneration"?: {
    "mode": "chapter-regeneration"
    "expectedBeat": {
    "artifactId": string
    "version": number
  }
    "expectedProse": {
    "artifactId": string
    "version": number
  }
  }
  }
  "proseRequestHeadSchema": {
    "chapter": number
    "expectedArtifactId": string
    "expectedHeadVersion": number
  }
  "proseSaveRequestHeadSchema": {
    "chapter": number
    "expectedArtifactId": string
    "expectedHeadVersion": number
    "expectedHumanStatus": "pending" | "approved"
  }
  "proseSaveRequestSchema": {
    "chapter": number
    "expectedArtifactId": string
    "expectedHeadVersion": number
    "expectedHumanStatus": "pending" | "approved"
    "content": {
    "text": string
  }
  }
  "proseTargetSchema": {
    "workId": string
    "kind": "prose"
    "chapter": number
  }
  "proseWorkflowSchema": {
    "workflowState": "ready-to-generate" | "awaiting-selection" | "awaiting-outline-review" | "outline-approved" | "awaiting-setting-review" | "setting-approved" | "awaiting-beat-review" | "beat-approved" | "awaiting-prose-review" | "prose-approved" | "failed"
    "nextStepId": JsonValue
    "allowedActions": Array<string>
  }
  "selectCreativeRequestSchema": {
    "directionId": string
    "expectedHeadVersion": number
  }
  "settingApproveRequestSchema": {
    "content": {
    "overview": string
    "world": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
    "characters": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
    "factions": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
    "relationships": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
    "extensions": Array<{
    "sectionId"?: string
    "title": string
    "items": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
  }>
  }
    "expectedHeadVersion": number
  }
  "settingApproveResponseSchema": {
    "id": string
    "workId": string
    "kind": "setting"
    "chapter"?: never
    "version": number
    "content": {
    "overview": string
    "world": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "characters": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "factions": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "relationships": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "extensions": Array<{
    "sectionId": string
    "title": string
    "items": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
  }>
  }
    "humanStatus": "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
  "settingArtifactSchema": {
    "id": string
    "workId": string
    "kind": "setting"
    "chapter"?: never
    "version": number
    "content": {
    "overview": string
    "world": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "characters": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "factions": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "relationships": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "extensions": Array<{
    "sectionId": string
    "title": string
    "items": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
  }>
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }
  "settingContentSchema": {
    "overview": string
    "world": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "characters": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "factions": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "relationships": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
    "extensions": Array<{
    "sectionId": string
    "title": string
    "items": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
  }>
  }
  "settingDraftSchema": {
    "overview": string
    "world": Array<{
    "title": string
    "content": string
  }>
    "characters": Array<{
    "title": string
    "content": string
  }>
    "factions": Array<{
    "title": string
    "content": string
  }>
    "relationships": Array<{
    "title": string
    "content": string
  }>
    "extensions": Array<{
    "title": string
    "items": Array<{
    "title": string
    "content": string
  }>
  }>
  }
  "settingExtensionActionPathSchema": {
    "workId": string
    "requestId": string
  }
  "settingExtensionActionRequestSchema": {
    "requestId": string
    "expectedBase": {
    "artifactId": string
    "version": number
  }
  }
  "settingExtensionDraftSchema": {
    "title": string
    "items": Array<{
    "title": string
    "content": string
  }>
  }
  "settingExtensionErrorCodeSchema": "invalid-input" | "work-not-found" | "setting-extension-not-found" | "setting-extension-base-conflict" | "setting-extension-request-conflict" | "setting-extension-stale" | "setting-extension-chapter-pending" | "setting-extension-state-conflict" | "setting-extension-limit" | "setting-extension-invalid" | "internal-error"
  "settingExtensionImpactSchema": {
    "observedAt": string
    "approvedChapterCount": number
    "pendingChapterCount": number
    "continuityWarning": boolean
    "historicalArtifactsUnchanged": true
    "futureGeneration": "uses-after-approval"
    "automaticRewrite": false
    "existingFactMutation": false
  }
  "settingExtensionPathSchema": {
    "workId": string
    "requestId": string
  }
  "settingExtensionProposalRecordSchema": {
    "workId": string
    "requestId": string
    "expectedBase": {
    "artifactId": string
    "version": number
  }
    "request": {
    "requestId": string
    "expectedBase": {
    "artifactId": string
    "version": number
  }
    "extension": {
    "title": string
    "items": Array<{
    "title": string
    "content": string
  }>
  }
    "workId": string
  }
    "extension": {
    "sectionId": string
    "title": string
    "items": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
  }
    "status": "pending" | "approved" | "cancelled"
    "candidate": {
    "artifactId": string
    "version": number
  } | null
    "createdAt": string
    "updatedAt": string
  }
  "settingExtensionProposalRefSchema": {
    "workId": string
    "requestId": string
  }
  "settingExtensionProposeRequestSchema": {
    "requestId": string
    "expectedBase": {
    "artifactId": string
    "version": number
  }
    "extension": {
    "title": string
    "items": Array<{
    "title": string
    "content": string
  }>
  }
  }
  "settingExtensionReceiptSchema": {
    "requestId": string
    "workId": string
    "operation": "propose" | "approve" | "cancel"
    "outcome": "success" | "failed" | "unknown"
    "writeOutcome": "committed" | "not-committed" | "unknown"
    "proposal": {
    "workId": string
    "requestId": string
  } | null
    "candidate": {
    "artifactId": string
    "version": number
  } | null
    "errorCode": "invalid-input" | "work-not-found" | "setting-extension-not-found" | "setting-extension-base-conflict" | "setting-extension-request-conflict" | "setting-extension-stale" | "setting-extension-chapter-pending" | "setting-extension-state-conflict" | "setting-extension-limit" | "setting-extension-invalid" | "internal-error" | null
  }
  "settingExtensionResourceSchema": {
    "kind": "setting-extension"
    "workId": string
    "requestId": string
    "impact": {
    "observedAt": string
    "approvedChapterCount": number
    "pendingChapterCount": number
    "continuityWarning": boolean
    "historicalArtifactsUnchanged": true
    "futureGeneration": "uses-after-approval"
    "automaticRewrite": false
    "existingFactMutation": false
  }
    "status": "none"
    "proposal": null
    "base": null
    "extension": null
    "candidate": null
    "createdAt": null
    "updatedAt": null
  } | {
    "kind": "setting-extension"
    "workId": string
    "requestId": string
    "impact": {
    "observedAt": string
    "approvedChapterCount": number
    "pendingChapterCount": number
    "continuityWarning": boolean
    "historicalArtifactsUnchanged": true
    "futureGeneration": "uses-after-approval"
    "automaticRewrite": false
    "existingFactMutation": false
  }
    "status": "pending" | "approved" | "cancelled" | "stale"
    "proposal": {
    "workId": string
    "requestId": string
  }
    "base": {
    "artifactId": string
    "version": number
  }
    "extension": {
    "sectionId": string
    "title": string
    "items": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
  }
    "candidate": {
    "artifactId": string
    "version": number
  } | null
    "createdAt": string
    "updatedAt": string
  }
  "settingExtensionSchema": {
    "sectionId": string
    "title": string
    "items": Array<{
    "itemId": string
    "title": string
    "content": string
  }>
  }
  "settingHintSchema": {
    "title": string
    "content": string
  }
  "settingReviewDraftSchema": {
    "overview": string
    "world": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
    "characters": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
    "factions": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
    "relationships": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
    "extensions": Array<{
    "sectionId"?: string
    "title": string
    "items": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
  }>
  }
  "startChapterRequestSchema": {
    "chapter": number
    "expectedPreviousProseId": string
    "expectedPreviousProseVersion": number
  }
  "stepExperimentInputSchema": {
    "seed": string
    "upstream"?: {
    [key: string]: string | number | boolean | null | Array<JsonValue> | {
    [key: string]: JsonValue
  }
  }
    "chapter"?: number
    "regeneration"?: {
    "content": {
    "directions": Array<{
    "directionId": string
    "title": string
    "hook": string
    "tags": Array<string>
    "synopsis": string
    "characters": Array<{
    "title": string
    "content": string
  }>
    "setting": Array<{
    "title": string
    "content": string
  }>
    "payoffs": Array<string>
    "outline": Array<{
    "title": string
    "content": string
  }>
  }>
  } | null
    "instructions": string
  } | {
    "content": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
    "ending": string
  }
    "instructions": string
  } | {
    "content": {
    "text": string
  }
    "instructions": string
  }
  }
  "stepExperimentRecordEffectiveConfigSchema": {
    "model": JsonValue
    "directionCount": number | null
    "thinking": "enabled" | "disabled" | null
    "temperature": JsonValue
    "topP": JsonValue
  }
  "stepExperimentRecordingSchema": {
    "status": "complete" | "incomplete" | "failed"
    "dir": string
    "error": JsonValue
  }
  "stepExperimentRecordInputSchema": {
    "formatVersion": 1
    "input": {
    "seed": string
    "upstream"?: {
    [key: string]: string | number | boolean | null | Array<JsonValue> | {
    [key: string]: JsonValue
  }
  }
    "chapter"?: number
    "regeneration"?: {
    "content": {
    "directions": Array<{
    "directionId": string
    "title": string
    "hook": string
    "tags": Array<string>
    "synopsis": string
    "characters": Array<{
    "title": string
    "content": string
  }>
    "setting": Array<{
    "title": string
    "content": string
  }>
    "payoffs": Array<string>
    "outline": Array<{
    "title": string
    "content": string
  }>
  }>
  } | null
    "instructions": string
  } | {
    "content": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
    "ending": string
  }
    "instructions": string
  } | {
    "content": {
    "text": string
  }
    "instructions": string
  }
  }
    "sources": {
    "input": "input-file" | "seed-file"
    "inputPath": JsonValue
    "systemPromptPath": JsonValue
    "configPath": JsonValue
  }
  }
  "stepExperimentRecordInvocationSchema": {
    "formatVersion": 1
    "captured": boolean
    "capturedAt": JsonValue
    "system": JsonValue
    "prompt": JsonValue
    "model": JsonValue
    "attemptId": JsonValue
    "effectiveConfig": {
    "model": JsonValue
    "directionCount": number | null
    "thinking": "enabled" | "disabled" | null
    "temperature": JsonValue
    "topP": JsonValue
  } | null
    "generation": {
    "thinking": "enabled" | "disabled" | null
    "temperature": JsonValue
    "topP": JsonValue
  } | null
    "sdkOptions": {
    "temperature": JsonValue
    "topP": JsonValue
    "providerOptions": string | number | boolean | null | Array<JsonValue> | {
    [key: string]: JsonValue
  } | null
  } | null
    "maxOutputTokens": JsonValue
    "maxRetries": JsonValue
    "requestTimeoutMs": JsonValue
  }
  "stepExperimentRecordMetaSchema": {
    "formatVersion": 1
    "complete": boolean
    "status": "in-progress" | "complete" | "incomplete"
    "runId": JsonValue
    "stepId": "caption" | "creative" | "outline" | "setting" | "beat" | "prose" | null
    "executionMode": "live" | null
    "model": JsonValue
    "startedAt": JsonValue
    "finishedAt": JsonValue
    "gitCommit": JsonValue
    "gitDirty": JsonValue
    "sources": {
    "input": "input-file" | "seed-file"
    "inputPath": JsonValue
    "systemPromptPath": JsonValue
    "configPath": JsonValue
  } | null
    "files": {
    "input": "input.json"
    "invocation": "invocation.json"
    "result": "result.json"
    "meta": "meta.json"
  }
  }
  "stepExperimentRecordRequestSchema": {
    "dir": string
    "sources": {
    "input": "input-file" | "seed-file"
    "inputPath": JsonValue
    "systemPromptPath": JsonValue
    "configPath": JsonValue
  }
    "version": {
    "gitCommit": JsonValue
    "gitDirty": JsonValue
  }
  }
  "stepExperimentRecordResultSchema": {
    "formatVersion": 1
    "status": "succeeded" | "failed" | "unknown"
    "content": string | number | boolean | null | Array<JsonValue> | {
    [key: string]: JsonValue
  } | null
    "diagnostic": {
    "code": JsonValue
    "retryable": JsonValue
    "error": JsonValue
    "telemetry": Array<{
    "requestId"?: string
    "chapter"?: number
    "stepId": string
    "attemptId": string
    "model": string
    "ok": boolean
    "latencyMs": number
    "inputTokens"?: number
    "outputTokens"?: number
    "finishReason"?: string
    "error"?: string
    "generation"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "promptChars": number
    "promptHash": string
    "systemHash": string
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }>
  }
  }
  "stepExperimentRequestSchema": {
    "stepId": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "input": {
    "seed": string
    "upstream"?: {
    [key: string]: string | number | boolean | null | Array<JsonValue> | {
    [key: string]: JsonValue
  }
  }
    "chapter"?: number
    "regeneration"?: {
    "content": {
    "directions": Array<{
    "directionId": string
    "title": string
    "hook": string
    "tags": Array<string>
    "synopsis": string
    "characters": Array<{
    "title": string
    "content": string
  }>
    "setting": Array<{
    "title": string
    "content": string
  }>
    "payoffs": Array<string>
    "outline": Array<{
    "title": string
    "content": string
  }>
  }>
  } | null
    "instructions": string
  } | {
    "content": {
    "title": string
    "goal": string
    "writingPlan": Array<{
    "itemId"?: string
    "title": string
    "content": string
  }>
    "ending": string
  }
    "instructions": string
  } | {
    "content": {
    "text": string
  }
    "instructions": string
  }
  }
    "systemPrompt"?: string
    "config"?: {
    "model"?: string
    "directionCount"?: number
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "record"?: {
    "dir": string
    "sources": {
    "input": "input-file" | "seed-file"
    "inputPath": JsonValue
    "systemPromptPath": JsonValue
    "configPath": JsonValue
  }
    "version": {
    "gitCommit": JsonValue
    "gitDirty": JsonValue
  }
  }
  }
  "stepExperimentResponseSchema": {
    "runId": string
    "stepId": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "executionMode": "live"
    "model": string
    "telemetry": Array<{
    "requestId"?: string
    "chapter"?: number
    "stepId": string
    "attemptId": string
    "model": string
    "ok": boolean
    "latencyMs": number
    "inputTokens"?: number
    "outputTokens"?: number
    "finishReason"?: string
    "error"?: string
    "generation"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "promptChars": number
    "promptHash": string
    "systemHash": string
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }>
    "kind": "succeeded"
    "content": string | number | boolean | null | Array<JsonValue> | {
    [key: string]: JsonValue
  }
    "recording"?: {
    "status": "complete" | "incomplete" | "failed"
    "dir": string
    "error": JsonValue
  }
  } | {
    "runId": string
    "stepId": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "executionMode": "live"
    "model": string
    "telemetry": Array<{
    "requestId"?: string
    "chapter"?: number
    "stepId": string
    "attemptId": string
    "model": string
    "ok": boolean
    "latencyMs": number
    "inputTokens"?: number
    "outputTokens"?: number
    "finishReason"?: string
    "error"?: string
    "generation"?: {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
  }
    "promptChars": number
    "promptHash": string
    "systemHash": string
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }>
    "kind": "failed"
    "code": string
    "retryable": boolean
    "recording"?: {
    "status": "complete" | "incomplete" | "failed"
    "dir": string
    "error": JsonValue
  }
  }
  "validationIssueSchema": {
    "path": Array<JsonValue>
    "code": string
    "message": string
  }
  "workCreateRequestSchema": {
    "seed": string
    "title"?: string
  }
  "workDetailSchema": {
    "id": string
    "title": string
    "seed": string
    "config": {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPrompt"?: string
    "skills"?: Array<string>
    "tools"?: Array<string>
    "directionCount"?: number
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }
    "createdAt": string
    "artifacts": Array<{
    "id": string
    "workId": string
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "version": number
    "content": string | number | boolean | null | Array<JsonValue> | {
    [key: string]: JsonValue
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }>
  }
  "workListResponseSchema": Array<{
    "id": string
    "title": string
    "seedPreview": string
    "chapterCount": number
  }>
  "workSchema": {
    "id": string
    "title": string
    "seed": string
    "config": {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPrompt"?: string
    "skills"?: Array<string>
    "tools"?: Array<string>
    "directionCount"?: number
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }
    "createdAt": string
  }
  "workSummarySchema": {
    "id": string
    "title": string
    "seedPreview": string
    "chapterCount": number
  }
  "workViewEnvelopeSchema": {
    "id": string
    "title": string
    "seed": string
    "config": {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPrompt"?: string
    "skills"?: Array<string>
    "tools"?: Array<string>
    "directionCount"?: number
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }
    "createdAt": string
    "artifacts": Array<{
    "id": string
    "workId": string
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "version": number
    "content": string | number | boolean | null | Array<JsonValue> | {
    [key: string]: JsonValue
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }>
    "currentChapter"?: number
    "chapters"?: Array<{
    "chapter": number
    "title": string
    "beatStatus": "pending" | "approved" | null
    "proseStatus": "pending" | "approved" | null
    "allowedActions": Array<string>
    "needsContinuityReview": boolean
  }>
    "workflowState": "ready-to-generate" | "awaiting-selection" | "awaiting-outline-review" | "outline-approved" | "awaiting-setting-review" | "setting-approved" | "awaiting-beat-review" | "beat-approved" | "awaiting-prose-review" | "prose-approved" | "failed"
    "allowedActions": Array<string>
    "nextStepId": JsonValue
  }
  "workViewSchema": {
    "id": string
    "title": string
    "seed": string
    "config": {
    "thinking"?: "enabled" | "disabled"
    "temperature"?: number
    "topP"?: number
    "model"?: string
    "systemPrompt"?: string
    "skills"?: Array<string>
    "tools"?: Array<string>
    "directionCount"?: number
    "configRevision"?: number
    "configFiles"?: Array<{
    "id": string
    "sha256": string
  }>
  }
    "createdAt": string
    "artifacts": Array<{
    "id": string
    "workId": string
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "version": number
    "content": string | number | boolean | null | Array<JsonValue> | {
    [key: string]: JsonValue
  }
    "humanStatus": "pending" | "approved"
    "createdAt": string
    "inputs"?: Array<{
    "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
    "chapter"?: number
    "artifactId": string
    "version": number
  }>
  }>
    "currentChapter"?: number
    "chapters"?: Array<{
    "chapter": number
    "title": string
    "beatStatus": "pending" | "approved" | null
    "proseStatus": "pending" | "approved" | null
    "allowedActions": Array<string>
    "needsContinuityReview": boolean
  }>
    "workflowState": "ready-to-generate" | "awaiting-selection" | "awaiting-outline-review" | "outline-approved" | "awaiting-setting-review" | "setting-approved" | "awaiting-beat-review" | "beat-approved" | "awaiting-prose-review" | "prose-approved" | "failed"
    "allowedActions": Array<string>
    "nextStepId": JsonValue
  }
  }
}

export type RpcRequestOptions = { init?: RequestInit }
export type RpcResponse = { ok: boolean; status: number; json: () => Promise<JsonValue> }

export interface paths {
  "/api/config": Record<string, never>
  "/api/health": Record<string, never>
  "/api/works": Record<string, never>
  "/api/works/{id}": Record<string, never>
  "/api/works/{id}/artifacts/creative": Record<string, never>
  "/api/works/{id}/artifacts/creative/select": Record<string, never>
  "/api/works/{id}/artifacts/creative/regenerate": Record<string, never>
  "/api/works/{id}/artifacts/outline": Record<string, never>
  "/api/works/{id}/artifacts/outline/approve": Record<string, never>
  "/api/works/{id}/artifacts/setting/approve": Record<string, never>
  "/api/works/{id}/advance": Record<string, never>
  "/api/works/{id}/chapters/start": Record<string, never>
  "/api/works/{id}/telemetry": Record<string, never>
  "/api/works/{id}/approve": Record<string, never>
  "/api/works/{id}/artifacts/{kind}/{chapter}/versions/{version}": Record<string, never>
  "/api/works/{id}/artifacts/beat/approve": Record<string, never>
  "/api/works/{id}/artifacts/beat/regenerate": Record<string, never>
  "/api/works/{id}/artifacts/beat/select": Record<string, never>
  "/api/works/{id}/artifacts/prose/approve": Record<string, never>
  "/api/works/{id}/artifacts/prose/regenerate": Record<string, never>
  "/api/works/{id}/artifacts/prose/save": Record<string, never>
  "/api/works/{id}/agent-config": Record<string, never>
  "/api/works/{id}/agent-files": Record<string, never>
  "/api/works/{id}/agent-files/{fileId}": Record<string, never>
  "/api/works/{id}/bad-examples": Record<string, never>
  "/api/works/{id}/bad-examples/{sampleId}": Record<string, never>
  "/api/works/{id}/setting-extensions/{requestId}": Record<string, never>
  "/api/works/{id}/setting-extensions": Record<string, never>
  "/api/works/{id}/setting-extensions/{requestId}/approve": Record<string, never>
  "/api/works/{id}/setting-extensions/{requestId}/cancel": Record<string, never>
}

export type RpcRouteTree = {
  "api": {
    "config": {
      $get: (args?: undefined, options?: RpcRequestOptions) => Promise<RpcResponse>
    }
    "health": {
      $get: (args?: undefined, options?: RpcRequestOptions) => Promise<RpcResponse>
    }
    "works": {
      $get: (args?: undefined, options?: RpcRequestOptions) => Promise<RpcResponse>
      $post: (args: { json: components["schemas"]["workCreateRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
      ":id": {
        $get: (args: { param: { id: string } }, options?: RpcRequestOptions) => Promise<RpcResponse>
        "artifacts": {
          "creative": {
            $put: (args: { param: { id: string }; json: components["schemas"]["creativeDraftRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
            "select": {
              $post: (args: { param: { id: string }; json: components["schemas"]["selectCreativeRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
            }
            "regenerate": {
              $post: (args: { param: { id: string }; json: components["schemas"]["creativeRegenerateRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
            }
          }
          "outline": {
            $put: (args: { param: { id: string }; json: components["schemas"]["outlineDraftRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
            "approve": {
              $post: (args: { param: { id: string }; json: components["schemas"]["outlineApprovalRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
            }
          }
          "setting": {
            "approve": {
              $post: (args: { param: { id: string }; json: components["schemas"]["settingApproveRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
            }
          }
          ":kind": {
            ":chapter": {
              "versions": {
                ":version": {
                  $get: (args: { param: { id: string; kind: string; chapter: string; version: string }; query: { artifactId: string } }, options?: RpcRequestOptions) => Promise<RpcResponse>
                }
              }
            }
          }
          "beat": {
            "approve": {
              $post: (args: { param: { id: string }; json: components["schemas"]["beatApproveRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
            }
            "regenerate": {
              $post: (args: { param: { id: string }; json: components["schemas"]["beatRegenerateRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
            }
            "select": {
              $post: (args: { param: { id: string }; json: components["schemas"]["beatVariantSelectionRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
            }
          }
          "prose": {
            "approve": {
              $post: (args: { param: { id: string }; json: components["schemas"]["proseApproveRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
            }
            "regenerate": {
              $post: (args: { param: { id: string }; json: components["schemas"]["proseRegenerateRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
            }
            "save": {
              $post: (args: { param: { id: string }; json: components["schemas"]["proseSaveRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
            }
          }
        }
        "advance": {
          $post: (args: { param: { id: string } }, options?: RpcRequestOptions) => Promise<RpcResponse>
        }
        "chapters": {
          "start": {
            $post: (args: { param: { id: string }; json: components["schemas"]["startChapterRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
          }
        }
        "telemetry": {
          $get: (args: { param: { id: string }; query: { requestId?: string; attemptId?: string } }, options?: RpcRequestOptions) => Promise<RpcResponse>
        }
        "approve": {
          $post: (args: { param: { id: string }; json: components["schemas"]["approveRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
        }
        "agent-config": {
          $get: (args: { param: { id: string } }, options?: RpcRequestOptions) => Promise<RpcResponse>
          $put: (args: { param: { id: string }; json: components["schemas"]["authorConfigSaveSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
        }
        "agent-files": {
          $post: (args: { param: { id: string }; json: components["schemas"]["agentFileUploadSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
          ":fileId": {
            $get: (args: { param: { id: string; fileId: string } }, options?: RpcRequestOptions) => Promise<RpcResponse>
          }
        }
        "bad-examples": {
          $post: (args: { param: { id: string }; json: Omit<components["schemas"]["badExampleRequestSchema"], "note"> & { note?: string } }, options?: RpcRequestOptions) => Promise<RpcResponse>
          $get: (args: { param: { id: string }; query: { chapter?: string; after?: string } }, options?: RpcRequestOptions) => Promise<RpcResponse>
          ":sampleId": {
            $get: (args: { param: { id: string; sampleId: string } }, options?: RpcRequestOptions) => Promise<RpcResponse>
          }
        }
        "setting-extensions": {
          ":requestId": {
            $get: (args: { param: { id: string; requestId: string } }, options?: RpcRequestOptions) => Promise<RpcResponse>
            "approve": {
              $post: (args: { param: { id: string; requestId: string }; json: components["schemas"]["settingExtensionActionRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
            }
            "cancel": {
              $post: (args: { param: { id: string; requestId: string }; json: components["schemas"]["settingExtensionActionRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
            }
          }
          $post: (args: { param: { id: string }; json: components["schemas"]["settingExtensionProposeRequestSchema"] }, options?: RpcRequestOptions) => Promise<RpcResponse>
        }
      }
    }
  }
}
