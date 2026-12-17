/* Generated from packages/contracts/openapi.json by scripts/generate-ts-types.mjs. Do not edit by hand. */
export type JsonValue = string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue }

export interface components {
  schemas: {
  "advanceOutcomeDtoSchema": { "kind": "advanced"; "stepId": string; "state": components["schemas"]["pipelineStateSchema"]; "beatCommand"?: components["schemas"]["beatCommandObservationSchema"]; "proseCommand"?: components["schemas"]["proseCommandObservationSchema"]; "telemetry": Array<components["schemas"]["llmTelemetrySchema"]> } | { "kind": "awaiting-approval"; "state": components["schemas"]["pipelineStateSchema"]; "telemetry": Array<components["schemas"]["llmTelemetrySchema"]> } | { "kind": "complete"; "state": components["schemas"]["pipelineStateSchema"]; "telemetry": Array<components["schemas"]["llmTelemetrySchema"]> } | { "kind": "failed"; "stepId": string; "code": string; "retryable": boolean; "attemptId"?: string; "state": components["schemas"]["pipelineStateSchema"]; "beatCommand"?: components["schemas"]["beatCommandObservationSchema"]; "proseCommand"?: components["schemas"]["proseCommandObservationSchema"]; "inputBudget"?: components["schemas"]["beatInputBudgetSchema"] | components["schemas"]["proseInputBudgetSchema"]; "telemetry": Array<components["schemas"]["llmTelemetrySchema"]> }
  "advanceOutcomeSchema": { "kind": "advanced"; "stepId": string; "state": components["schemas"]["pipelineStateSchema"]; "beatCommand"?: components["schemas"]["beatCommandObservationSchema"]; "proseCommand"?: components["schemas"]["proseCommandObservationSchema"] } | { "kind": "awaiting-approval"; "state": components["schemas"]["pipelineStateSchema"] } | { "kind": "complete"; "state": components["schemas"]["pipelineStateSchema"] } | { "kind": "failed"; "stepId": string; "code": string; "retryable": boolean; "attemptId"?: string; "state": components["schemas"]["pipelineStateSchema"]; "beatCommand"?: components["schemas"]["beatCommandObservationSchema"]; "proseCommand"?: components["schemas"]["proseCommandObservationSchema"]; "inputBudget"?: components["schemas"]["beatInputBudgetSchema"] | components["schemas"]["proseInputBudgetSchema"] }
  "agentConfigSchema": { "thinking"?: "enabled" | "disabled"; "temperature"?: number; "topP"?: number; "model"?: components["schemas"]["modelIdSchema"]; "systemPrompt"?: string; "skills"?: Array<string>; "tools"?: Array<string>; "directionCount"?: number; "configRevision"?: number; "configFiles"?: Array<{ "id": string; "sha256": string }> }
  "agentFileReadSchema": { "file": components["schemas"]["agentFileSchema"]; "text": string }
  "agentFileSchema": { "id": string; "workId": string; "kind": "prompt" | "skill"; "name": string; "description": string; "sha256": string; "byteLength": number; "createdAt": string }
  "agentFileUploadSchema": { "requestId": string; "kind": "prompt" | "skill"; "text": string }
  "apiErrorSchema": { "code": string; "retryable": boolean; "attemptId"?: string; "message": string; "issues"?: Array<components["schemas"]["validationIssueSchema"]>; "issueCount"?: number; "issuesTruncated"?: boolean }
  "appConfigSchema": { "demo": boolean }
  "approveRequestSchema": { "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"; "chapter"?: number }
  "artifactEnvelopeSchema": { "id": string; "workId": string; "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"; "chapter"?: number; "version": number; "content": components["schemas"]["jsonValueSchema"]; "humanStatus": "pending" | "approved"; "createdAt": string; "inputs"?: Array<components["schemas"]["artifactInputSchema"]> }
  "artifactInputSchema": { "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"; "chapter"?: number; "artifactId": string; "version": number }
  "artifactRefSchema": { "artifactId": string; "version": number }
  "artifactSchema": components["schemas"]["artifactEnvelopeSchema"]
  "authorConfigDocumentSchema": { "preferences": components["schemas"]["authorPreferencesSchema"]; "defaults": components["schemas"]["authorStepConfigSchema"]; "steps": { "caption"?: components["schemas"]["authorStepConfigSchema"]; "creative"?: components["schemas"]["authorStepConfigSchema"]; "outline"?: components["schemas"]["authorStepConfigSchema"]; "setting"?: components["schemas"]["authorStepConfigSchema"]; "beat"?: components["schemas"]["authorStepConfigSchema"]; "prose"?: components["schemas"]["authorStepConfigSchema"] } }
  "authorConfigReceiptSchema": { "workId": string; "requestId": string; "revision": number; "document": components["schemas"]["authorConfigDocumentSchema"] }
  "authorConfigSaveSchema": { "requestId": string; "expectedRevision": number; "document": components["schemas"]["authorConfigDocumentSchema"] }
  "authorConfigViewSchema": { "workId": string; "revision": number; "document": components["schemas"]["authorConfigDocumentSchema"]; "files": Array<components["schemas"]["agentFileSchema"]>; "effective": Array<components["schemas"]["effectiveAuthorStepSchema"]> }
  "authorPreferencesSchema": { "style"?: string; "genre"?: string; "payoff"?: string }
  "authorStepConfigSchema": { "thinking"?: "enabled" | "disabled"; "temperature"?: number; "topP"?: number; "model"?: components["schemas"]["modelIdSchema"]; "systemPromptRef"?: string | null; "skills"?: Array<string>; "tools"?: Array<never>; "directionCount"?: number }
  "authorStepIdSchema": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"
  "badExamplePageSchema": { "workId": string; "chapter"?: number; "after"?: number; "items": Array<components["schemas"]["badExampleSchema"]>; "nextCursor"?: number }
  "badExampleQuerySchema": { "chapter"?: number; "after"?: number }
  "badExampleRequestSchema": { "requestId": string; "chapter": number; "sourceArtifactId": string; "sourceVersion": number; "sourceHash": string; "start": number; "end": number; "text": string; "note"?: string }
  "badExampleSchema": { "id": string; "workId": string; "chapter": number; "sourceArtifactId": string; "sourceVersion": number; "sourceHash": string; "start": number; "end": number; "text": string; "note": string; "createdAt": string }
  "beatApproveRequestSchema": { "chapter": number; "expectedArtifactId": string; "expectedHeadVersion": number; "content": components["schemas"]["beatReviewDraftSchema"] }
  "beatArtifactSchema": { "id": string; "workId": string; "kind": "beat"; "chapter": number; "version": number; "content": components["schemas"]["beatContentSchema"]; "humanStatus": "pending" | "approved"; "createdAt": string; "inputs"?: Array<components["schemas"]["artifactInputSchema"]> }
  "beatCommandErrorSchema": { "code": string; "retryable": boolean; "attemptId"?: string; "message": string; "issues"?: Array<components["schemas"]["validationIssueSchema"]>; "issueCount"?: number; "issuesTruncated"?: boolean; "command": components["schemas"]["beatCommandObservationSchema"]; "telemetry"?: Array<components["schemas"]["llmTelemetrySchema"]>; "workflow"?: components["schemas"]["beatWorkflowSchema"]; "inputBudget"?: components["schemas"]["beatInputBudgetSchema"] }
  "beatCommandObservationSchema": { "requestId": string; "operation": components["schemas"]["beatOperationSchema"]; "executionMode": "demo" | "live"; "latencyMs": number; "kind": "execution-result"; "target": components["schemas"]["beatTargetSchema"]; "expectedHead": components["schemas"]["beatHeadSchema"] | null; "regeneration"?: components["schemas"]["chapterRegenerationBindingSchema"]; "writeOutcome": "committed" | "not-committed" | "unknown"; "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"; "attemptIds": Array<string>; "resultHead"?: { "artifactId": string; "version": number; "humanStatus": "pending" | "approved" } } | { "requestId": string; "operation": components["schemas"]["beatOperationSchema"]; "executionMode": "demo" | "live"; "latencyMs": number; "kind": "request-rejected"; "writeOutcome": "not-committed"; "regeneration"?: components["schemas"]["chapterRegenerationBindingSchema"]; "failureStage": "request"; "attemptIds": Array<string> }
  "beatCommandResponseSchema": { "artifact": components["schemas"]["beatArtifactSchema"]; "comparison"?: components["schemas"]["beatVariantComparisonSchema"]; "command": components["schemas"]["beatCommandObservationSchema"]; "workflow": components["schemas"]["beatWorkflowSchema"]; "telemetry": Array<components["schemas"]["llmTelemetrySchema"]> }
  "beatContentSchema": { "title": string; "goal": string; "writingPlan": Array<{ "itemId": string; "title": string; "content": string }>; "ending": string }
  "beatDraftSchema": { "title": string; "goal": string; "writingPlan": Array<{ "title": string; "content": string }>; "ending": string }
  "beatEditDraftSchema": { "title": string; "goal": string; "writingPlan": Array<{ "itemId"?: string; "title": string; "content": string }>; "ending": string }
  "beatHeadSchema": { "artifactId": string; "version": number }
  "beatInputBudgetSchema": { "limit": number; "actualLength": number; "systemChars": number; "outlineChars": number; "settingChars": number; "previousChapterChars"?: number; "draftChars": number; "instructionsChars": number }
  "beatOperationSchema": "generate-beat" | "regenerate-beat" | "approve-beat"
  "beatRegenerateRequestSchema": { "chapter": number; "expectedArtifactId": string; "expectedHeadVersion": number; "content": components["schemas"]["beatEditDraftSchema"]; "instructions": string; "regeneration"?: components["schemas"]["chapterRegenerationBindingSchema"] }
  "beatRequestHeadSchema": { "chapter": number; "expectedArtifactId": string; "expectedHeadVersion": number }
  "beatReviewDraftSchema": { "title": string; "goal": string; "writingPlan": Array<{ "itemId"?: string; "title": string; "content": string }>; "ending": string }
  "beatTargetSchema": { "workId": string; "kind": "beat"; "chapter": number }
  "beatVariantComparisonSchema": { "original": components["schemas"]["beatArtifactSchema"]; "candidate": components["schemas"]["beatArtifactSchema"] }
  "beatVariantSelectionReceiptSchema": { "operation": "select-beat-variant"; "workId": string; "chapter": number; "expectedHead": { "artifactId": string; "version": number }; "originalHead": { "artifactId": string; "version": number }; "choice": "new" | "original"; "writeOutcome": "committed" | "not-committed"; "resultHead": { "artifactId": string; "version": number; "humanStatus": "pending" | "approved" } }
  "beatVariantSelectionRequestSchema": { "chapter": number; "expectedArtifactId": string; "expectedHeadVersion": number; "originalArtifactId": string; "originalVersion": number; "originalContent": components["schemas"]["beatContentSchema"]; "choice": "new" | "original" }
  "beatVariantSelectionResponseSchema": { "artifact": components["schemas"]["beatArtifactSchema"]; "comparison": components["schemas"]["beatVariantComparisonSchema"]; "choice": "new" | "original"; "selection": components["schemas"]["beatVariantSelectionReceiptSchema"] }
  "beatWorkflowSchema": { "workflowState": "ready-to-generate" | "awaiting-selection" | "awaiting-outline-review" | "outline-approved" | "awaiting-setting-review" | "setting-approved" | "awaiting-beat-review" | "beat-approved" | "awaiting-prose-review" | "prose-approved" | "failed"; "nextStepId": string | null; "allowedActions": Array<string> }
  "captionContentSchema": { "inputStage": "脑洞" | "设定" | "主线" | "模板"; "summary": string; "elements": Array<components["schemas"]["captionElementSchema"]>; "gaps": Array<string> }
  "captionElementSchema": { "kind": string; "content": string }
  "chapterRegenerationBindingSchema": { "mode": "chapter-regeneration"; "expectedBeat": components["schemas"]["artifactRefSchema"]; "expectedProse": components["schemas"]["artifactRefSchema"] }
  "chapterSummarySchema": { "chapter": number; "title": string; "beatStatus": "pending" | "approved" | null; "proseStatus": "pending" | "approved" | null; "allowedActions": Array<string>; "needsContinuityReview": boolean }
  "characterHintSchema": { "title": string; "content": string }
  "commandSummarySchema": { "command": components["schemas"]["beatCommandObservationSchema"] | components["schemas"]["proseCommandObservationSchema"]; "code": string; "recordedAt": string }
  "creativeContentSchema": { "directions": Array<components["schemas"]["creativePackSchema"]> }
  "creativeDraftRequestSchema": { "content": components["schemas"]["creativeContentSchema"]; "expectedHeadVersion": number }
  "creativePackSchema": { "directionId": string; "title": string; "hook": string; "tags": Array<string>; "synopsis": string; "characters": Array<components["schemas"]["characterHintSchema"]>; "setting": Array<components["schemas"]["settingHintSchema"]>; "payoffs": Array<string>; "outline": Array<components["schemas"]["outlineHintSchema"]> }
  "creativeRegenerateRequestSchema": { "expectedArtifactId": string | null; "expectedHeadVersion": number | null; "instructions": string }
  "diagnosticQuerySchema": { "requestId"?: string; "attemptId"?: string }
  "diagnosticResponseSchema": { "workId": string; "telemetry": Array<components["schemas"]["llmTelemetrySchema"]>; "commands": Array<components["schemas"]["commandSummarySchema"]>; "window": { "processInstanceId": string; "retention": "process-memory"; "llm": { "capacity": 1000; "oldestSeq": number | null; "latestSeq": number | null; "truncated": boolean }; "commands": { "capacity": 1000; "oldestSeq": number | null; "latestSeq": number | null; "truncated": boolean } } }
  "effectiveAuthorStepSchema": { "id": components["schemas"]["authorStepIdSchema"]; "model": components["schemas"]["modelIdSchema"]; "provider": "deepseek" | "longcat" | "kimi"; "configured": boolean; "executionMode": "demo" | "live"; "generation": components["schemas"]["generationParametersSchema"]; "appliedPreferences": components["schemas"]["authorPreferencesSchema"]; "systemPrompt": components["schemas"]["agentFileSchema"] | null; "skills": Array<components["schemas"]["agentFileSchema"]>; "tools": Array<never>; "directionCount": number }
  "gateRefSchema": { "kind": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"; "chapter"?: number }
  "generationParametersSchema": { "thinking"?: "enabled" | "disabled"; "temperature"?: number; "topP"?: number }
  "healthSchema": { "status": "ok" }
  "historicalArtifactRequestSchema": { "kind": "beat" | "prose"; "chapter": number; "version": number; "artifactId": string }
  "httpErrorSchema": components["schemas"]["beatCommandErrorSchema"] | components["schemas"]["proseCommandErrorSchema"] | components["schemas"]["apiErrorSchema"]
  "jsonValueSchema": JsonValue
  "llmTelemetrySchema": { "requestId"?: string; "chapter"?: number; "stepId": string; "attemptId": string; "model": string; "ok": boolean; "latencyMs": number; "inputTokens"?: number; "outputTokens"?: number; "finishReason"?: string; "error"?: string; "generation"?: components["schemas"]["generationParametersSchema"]; "promptChars": number; "promptHash": string; "systemHash": string; "configRevision"?: number; "configFiles"?: Array<{ "id": string; "sha256": string }> }
  "modelIdSchema": string
  "outlineApprovalRequestSchema": { "expectedArtifactId": string; "expectedHeadVersion": number }
  "outlineApprovalResponseSchema": { "id": string; "workId": string; "kind": "outline"; "chapter"?: never; "version": number; "content": components["schemas"]["outlineContentSchema"]; "humanStatus": "approved"; "createdAt": string; "inputs"?: Array<components["schemas"]["artifactInputSchema"]> }
  "outlineArcSchema": { "arcId": string; "title": string; "conflict": string; "development": string; "resolution": string; "segments": Array<components["schemas"]["outlineSegmentSchema"]> }
  "outlineContentSchema": { "arcs": Array<components["schemas"]["outlineArcSchema"]> }
  "outlineDraftRequestSchema": { "content": components["schemas"]["outlineDraftSchema"]; "expectedHeadVersion": number }
  "outlineDraftSchema": { "arcs": Array<{ "title": string; "conflict": string; "development": string; "resolution": string; "arcId"?: string; "segments": Array<{ "title": string; "summary": string; "outcome": string; "segmentId"?: string }> }> }
  "outlineHintSchema": { "title": string; "content": string }
  "outlineSegmentSchema": { "segmentId": string; "title": string; "summary": string; "outcome": string }
  "pipelineStateSchema": { "workId": string; "stage": "ready" | "blocked" | "awaiting-approval" | "complete"; "nextStepId": string | null; "pendingGate"?: components["schemas"]["gateRefSchema"] }
  "proseApproveRequestSchema": { "chapter": number; "expectedArtifactId": string; "expectedHeadVersion": number; "content": components["schemas"]["proseContentSchema"] }
  "proseArtifactSchema": { "id": string; "workId": string; "kind": "prose"; "chapter": number; "version": number; "content": components["schemas"]["proseEditDraftSchema"]; "humanStatus": "pending" | "approved"; "createdAt": string; "inputs"?: Array<components["schemas"]["artifactInputSchema"]> }
  "proseCommandErrorSchema": { "code": string; "retryable": boolean; "attemptId"?: string; "message": string; "issues"?: Array<components["schemas"]["validationIssueSchema"]>; "issueCount"?: number; "issuesTruncated"?: boolean; "command": components["schemas"]["proseCommandObservationSchema"]; "telemetry"?: Array<components["schemas"]["llmTelemetrySchema"]>; "workflow"?: components["schemas"]["proseWorkflowSchema"]; "inputBudget"?: components["schemas"]["proseInputBudgetSchema"] }
  "proseCommandObservationSchema": { "requestId": string; "operation": components["schemas"]["proseOperationSchema"]; "executionMode": "demo" | "live"; "latencyMs": number; "kind": "execution-result"; "target": components["schemas"]["proseTargetSchema"]; "expectedHead": components["schemas"]["proseHeadSchema"] | null; "regeneration"?: components["schemas"]["chapterRegenerationBindingSchema"]; "writeOutcome": "committed" | "not-committed" | "unknown"; "failureStage"?: "request" | "precondition" | "input" | "model" | "output" | "commit" | "response"; "attemptIds": Array<string>; "resultHead"?: { "artifactId": string; "version": number; "humanStatus": "pending" | "approved" } } | { "requestId": string; "operation": components["schemas"]["proseOperationSchema"]; "executionMode": "demo" | "live"; "latencyMs": number; "kind": "request-rejected"; "writeOutcome": "not-committed"; "regeneration"?: components["schemas"]["chapterRegenerationBindingSchema"]; "failureStage": "request"; "attemptIds": Array<string> }
  "proseCommandResponseSchema": { "artifact": components["schemas"]["proseArtifactSchema"]; "command": components["schemas"]["proseCommandObservationSchema"]; "workflow": components["schemas"]["proseWorkflowSchema"]; "telemetry": Array<components["schemas"]["llmTelemetrySchema"]> }
  "proseContentSchema": { "text": string }
  "proseEditDraftSchema": { "text": string }
  "proseHeadSchema": { "artifactId": string; "version": number; "humanStatus"?: "pending" | "approved" }
  "proseInputBudgetSchema": { "limit": number; "actualLength": number; "systemChars": number; "beatChars": number; "settingChars": number; "previousChapterChars"?: number; "draftChars": number; "instructionsChars": number }
  "proseOperationSchema": "generate-prose" | "regenerate-prose" | "approve-prose" | "save-prose"
  "proseRegenerateRequestSchema": { "chapter": number; "expectedArtifactId": string; "expectedHeadVersion": number; "content": components["schemas"]["proseEditDraftSchema"]; "instructions": string; "regeneration"?: components["schemas"]["chapterRegenerationBindingSchema"] }
  "proseRequestHeadSchema": { "chapter": number; "expectedArtifactId": string; "expectedHeadVersion": number }
  "proseSaveRequestHeadSchema": { "chapter": number; "expectedArtifactId": string; "expectedHeadVersion": number; "expectedHumanStatus": "pending" | "approved" }
  "proseSaveRequestSchema": { "chapter": number; "expectedArtifactId": string; "expectedHeadVersion": number; "expectedHumanStatus": "pending" | "approved"; "content": components["schemas"]["proseEditDraftSchema"] }
  "proseTargetSchema": { "workId": string; "kind": "prose"; "chapter": number }
  "proseWorkflowSchema": { "workflowState": "ready-to-generate" | "awaiting-selection" | "awaiting-outline-review" | "outline-approved" | "awaiting-setting-review" | "setting-approved" | "awaiting-beat-review" | "beat-approved" | "awaiting-prose-review" | "prose-approved" | "failed"; "nextStepId": string | null; "allowedActions": Array<string> }
  "selectCreativeRequestSchema": { "directionId": string; "expectedHeadVersion": number }
  "settingApproveRequestSchema": { "content": components["schemas"]["settingReviewDraftSchema"]; "expectedHeadVersion": number }
  "settingApproveResponseSchema": { "id": string; "workId": string; "kind": "setting"; "chapter"?: never; "version": number; "content": components["schemas"]["settingContentSchema"]; "humanStatus": "approved"; "createdAt": string; "inputs"?: Array<components["schemas"]["artifactInputSchema"]> }
  "settingArtifactSchema": { "id": string; "workId": string; "kind": "setting"; "chapter"?: never; "version": number; "content": components["schemas"]["settingContentSchema"]; "humanStatus": "pending" | "approved"; "createdAt": string; "inputs"?: Array<components["schemas"]["artifactInputSchema"]> }
  "settingContentSchema": { "overview": string; "world": Array<{ "itemId": string; "title": string; "content": string }>; "characters": Array<{ "itemId": string; "title": string; "content": string }>; "factions": Array<{ "itemId": string; "title": string; "content": string }>; "relationships": Array<{ "itemId": string; "title": string; "content": string }>; "extensions": Array<{ "sectionId": string; "title": string; "items": Array<{ "itemId": string; "title": string; "content": string }> }> }
  "settingDraftSchema": { "overview": string; "world": Array<{ "title": string; "content": string }>; "characters": Array<{ "title": string; "content": string }>; "factions": Array<{ "title": string; "content": string }>; "relationships": Array<{ "title": string; "content": string }>; "extensions": Array<{ "title": string; "items": Array<{ "title": string; "content": string }> }> }
  "settingExtensionActionPathSchema": { "workId": string; "requestId": string }
  "settingExtensionActionRequestSchema": { "requestId": string; "expectedBase": components["schemas"]["artifactRefSchema"] }
  "settingExtensionDraftSchema": { "title": string; "items": Array<{ "title": string; "content": string }> }
  "settingExtensionErrorCodeSchema": "invalid-input" | "work-not-found" | "setting-extension-not-found" | "setting-extension-base-conflict" | "setting-extension-request-conflict" | "setting-extension-stale" | "setting-extension-chapter-pending" | "setting-extension-state-conflict" | "setting-extension-limit" | "setting-extension-invalid" | "internal-error"
  "settingExtensionImpactSchema": { "observedAt": string; "approvedChapterCount": number; "pendingChapterCount": number; "continuityWarning": boolean; "historicalArtifactsUnchanged": true; "futureGeneration": "uses-after-approval"; "automaticRewrite": false; "existingFactMutation": false }
  "settingExtensionPathSchema": { "workId": string; "requestId": string }
  "settingExtensionProposalRecordSchema": { "workId": string; "requestId": string; "expectedBase": components["schemas"]["artifactRefSchema"]; "request": { "requestId": string; "expectedBase": components["schemas"]["artifactRefSchema"]; "extension": components["schemas"]["settingExtensionDraftSchema"]; "workId": string }; "extension": components["schemas"]["settingExtensionSchema"]; "status": "pending" | "approved" | "cancelled"; "candidate": components["schemas"]["artifactRefSchema"] | null; "createdAt": string; "updatedAt": string }
  "settingExtensionProposalRefSchema": { "workId": string; "requestId": string }
  "settingExtensionProposeRequestSchema": { "requestId": string; "expectedBase": components["schemas"]["artifactRefSchema"]; "extension": components["schemas"]["settingExtensionDraftSchema"] }
  "settingExtensionReceiptSchema": { "requestId": string; "workId": string; "operation": "propose" | "approve" | "cancel"; "outcome": "success" | "failed" | "unknown"; "writeOutcome": "committed" | "not-committed" | "unknown"; "proposal": components["schemas"]["settingExtensionActionPathSchema"] | null; "candidate": components["schemas"]["artifactRefSchema"] | null; "errorCode": components["schemas"]["settingExtensionErrorCodeSchema"] | null }
  "settingExtensionResourceSchema": { "kind": "setting-extension"; "workId": string; "requestId": string; "impact": components["schemas"]["settingExtensionImpactSchema"]; "status": "none"; "proposal": null; "base": null; "extension": null; "candidate": null; "createdAt": null; "updatedAt": null } | { "kind": "setting-extension"; "workId": string; "requestId": string; "impact": components["schemas"]["settingExtensionImpactSchema"]; "status": "pending" | "approved" | "cancelled" | "stale"; "proposal": components["schemas"]["settingExtensionActionPathSchema"]; "base": components["schemas"]["artifactRefSchema"]; "extension": components["schemas"]["settingExtensionSchema"]; "candidate": components["schemas"]["artifactRefSchema"] | null; "createdAt": string; "updatedAt": string }
  "settingExtensionSchema": { "sectionId": string; "title": string; "items": Array<{ "itemId": string; "title": string; "content": string }> }
  "settingHintSchema": { "title": string; "content": string }
  "settingReviewDraftSchema": { "overview": string; "world": Array<{ "itemId"?: string; "title": string; "content": string }>; "characters": Array<{ "itemId"?: string; "title": string; "content": string }>; "factions": Array<{ "itemId"?: string; "title": string; "content": string }>; "relationships": Array<{ "itemId"?: string; "title": string; "content": string }>; "extensions": Array<{ "sectionId"?: string; "title": string; "items": Array<{ "itemId"?: string; "title": string; "content": string }> }> }
  "startChapterRequestSchema": { "chapter": number; "expectedPreviousProseId": string; "expectedPreviousProseVersion": number }
  "stepExperimentInputSchema": { "seed": string; "upstream"?: { [key: string]: components["schemas"]["jsonValueSchema"] }; "chapter"?: number; "regeneration"?: { "content": components["schemas"]["creativeContentSchema"] | null; "instructions": string } | { "content": components["schemas"]["beatEditDraftSchema"]; "instructions": string } | { "content": components["schemas"]["proseEditDraftSchema"]; "instructions": string } }
  "stepExperimentRecordEffectiveConfigSchema": { "model": string | null; "directionCount": number | null; "thinking": "enabled" | "disabled" | null; "temperature": number | null; "topP": number | null }
  "stepExperimentRecordingSchema": { "status": "complete" | "incomplete" | "failed"; "dir": string; "error": string | null }
  "stepExperimentRecordInputSchema": { "formatVersion": 1; "input": components["schemas"]["stepExperimentInputSchema"]; "sources": { "input": "input-file" | "seed-file"; "inputPath": string | null; "systemPromptPath": string | null; "configPath": string | null } }
  "stepExperimentRecordInvocationSchema": { "formatVersion": 1; "captured": boolean; "capturedAt": string | null; "system": string | null; "prompt": string | null; "model": string | null; "attemptId": string | null; "effectiveConfig": components["schemas"]["stepExperimentRecordEffectiveConfigSchema"] | null; "generation": { "thinking": "enabled" | "disabled" | null; "temperature": number | null; "topP": number | null } | null; "sdkOptions": { "temperature": number | null; "topP": number | null; "providerOptions": components["schemas"]["jsonValueSchema"] | null } | null; "maxOutputTokens": number | null; "maxRetries": number | null; "requestTimeoutMs": number | null }
  "stepExperimentRecordMetaSchema": { "formatVersion": 1; "complete": boolean; "status": "in-progress" | "complete" | "incomplete"; "runId": string | null; "stepId": "caption" | "creative" | "outline" | "setting" | "beat" | "prose" | null; "executionMode": "live" | null; "model": string | null; "startedAt": string | null; "finishedAt": string | null; "gitCommit": string | null; "gitDirty": boolean | null; "sources": { "input": "input-file" | "seed-file"; "inputPath": string | null; "systemPromptPath": string | null; "configPath": string | null } | null; "files": { "input": "input.json"; "invocation": "invocation.json"; "result": "result.json"; "meta": "meta.json" } }
  "stepExperimentRecordRequestSchema": { "dir": string; "sources": { "input": "input-file" | "seed-file"; "inputPath": string | null; "systemPromptPath": string | null; "configPath": string | null }; "version": { "gitCommit": string | null; "gitDirty": boolean | null } }
  "stepExperimentRecordResultSchema": { "formatVersion": 1; "status": "succeeded" | "failed" | "unknown"; "content": components["schemas"]["jsonValueSchema"] | null; "diagnostic": { "code": string | null; "retryable": boolean | null; "error": string | null; "telemetry": Array<components["schemas"]["llmTelemetrySchema"]> } }
  "stepExperimentRequestSchema": { "stepId": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"; "input": components["schemas"]["stepExperimentInputSchema"]; "systemPrompt"?: string; "config"?: { "model"?: components["schemas"]["modelIdSchema"]; "directionCount"?: number; "thinking"?: "enabled" | "disabled"; "temperature"?: number; "topP"?: number }; "record"?: components["schemas"]["stepExperimentRecordRequestSchema"] }
  "stepExperimentResponseSchema": { "runId": string; "stepId": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"; "executionMode": "live"; "model": string; "telemetry": Array<components["schemas"]["llmTelemetrySchema"]>; "kind": "succeeded"; "content": components["schemas"]["jsonValueSchema"]; "recording"?: components["schemas"]["stepExperimentRecordingSchema"] } | { "runId": string; "stepId": "caption" | "creative" | "outline" | "setting" | "beat" | "prose"; "executionMode": "live"; "model": string; "telemetry": Array<components["schemas"]["llmTelemetrySchema"]>; "kind": "failed"; "code": string; "retryable": boolean; "recording"?: components["schemas"]["stepExperimentRecordingSchema"] }
  "validationIssueSchema": { "path": Array<string | number>; "code": string; "message": string }
  "workCreateRequestSchema": { "seed": string; "title"?: string }
  "workDetailSchema": { "id": string; "title": string; "seed": string; "config": components["schemas"]["agentConfigSchema"]; "createdAt": string; "artifacts": Array<components["schemas"]["artifactSchema"]> }
  "workListResponseSchema": Array<components["schemas"]["workSummarySchema"]>
  "workSchema": { "id": string; "title": string; "seed": string; "config": components["schemas"]["agentConfigSchema"]; "createdAt": string }
  "workSummarySchema": { "id": string; "title": string; "seedPreview": string; "chapterCount": number }
  "workViewEnvelopeSchema": { "id": string; "title": string; "seed": string; "config": components["schemas"]["agentConfigSchema"]; "createdAt": string; "artifacts": Array<components["schemas"]["artifactSchema"]>; "currentChapter"?: number; "chapters"?: Array<components["schemas"]["chapterSummarySchema"]>; "workflowState": "ready-to-generate" | "awaiting-selection" | "awaiting-outline-review" | "outline-approved" | "awaiting-setting-review" | "setting-approved" | "awaiting-beat-review" | "beat-approved" | "awaiting-prose-review" | "prose-approved" | "failed"; "allowedActions": Array<string>; "nextStepId": string | null }
  "workViewSchema": components["schemas"]["workViewEnvelopeSchema"]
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
