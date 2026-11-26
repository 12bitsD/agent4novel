import { hc } from 'hono/client'
import type { AppType } from '@agent4novel/server/api'
import type {
  AgentFileUpload, ApproveRequest, AuthorConfigSave, BeatApproveRequest, BeatRegenerateRequest, BeatVariantSelectionRequest,
  CreativeDraftRequest, CreativeRegenerateRequest, SelectCreativeRequest, OutlineApprovalRequest, OutlineDraftRequest,
  ProseApproveRequest, ProseRegenerateRequest, ProseSaveRequest, SettingApproveRequest, SettingExtensionActionRequest,
  SettingExtensionProposeRequest, StartChapterRequest, WorkCreateRequest, BadExampleRequest,
} from '@agent4novel/contracts'

const client = hc<AppType>('')

const creativePack = {
  directionId: 'direction-1', title: '方向', hook: '钩子', tags: ['tag'], synopsis: '梗概',
  characters: [{ title: '人物', content: '人物内容' }], setting: [{ title: '地点', content: '地点内容' }],
  payoffs: ['回收'], outline: [{ title: '大纲', content: '大纲内容' }],
}
const creativeContent = { directions: [creativePack] }
const outlineSegment = { title: '剧情点', summary: '概要', outcome: '结果' }
const outlineDraft = {
  arcs: [
    { title: '弧线一', conflict: '冲突', development: '发展', resolution: '解决', segments: [outlineSegment, outlineSegment] },
    { title: '弧线二', conflict: '冲突', development: '发展', resolution: '解决', segments: [outlineSegment, outlineSegment] },
    { title: '弧线三', conflict: '冲突', development: '发展', resolution: '解决', segments: [outlineSegment, outlineSegment] },
  ],
}
const settingItem = { itemId: 'item-1', title: '条目', content: '内容' }
const settingReview = {
  overview: '概览', world: [settingItem], characters: [settingItem], factions: [], relationships: [], extensions: [],
}
const beatContent = { title: '章纲', goal: '目标', writingPlan: [{ itemId: 'beat-1', title: '写作点', content: '内容' }], ending: '结尾' }
const proseContent = { text: '正文' }
const authorDocument = { preferences: {}, defaults: {}, steps: {} }
const base = { artifactId: 'artifact-1', version: 1 }
const requestId = '00000000-0000-4000-8000-000000000001'

// This file is intentionally not imported at runtime. It is a compile-time
// exhaustive boundary sentinel: removing one route or changing one schema
// makes this file fail typecheck without a cast, any, or unknown escape hatch.
void client.api.config.$get()
void client.api.health.$get()
void client.api.works.$get()
void client.api.works.$post({ json: { seed: 'seed' } })
void client.api.works[':id'].$get({ param: { id: 'work-1' } })
void client.api.works[':id'].artifacts.creative.$put({ param: { id: 'work-1' }, json: { content: creativeContent, expectedHeadVersion: 1 } })
void client.api.works[':id'].artifacts.creative.select.$post({ param: { id: 'work-1' }, json: { directionId: 'direction-1', expectedHeadVersion: 1 } })
void client.api.works[':id'].artifacts.creative.regenerate.$post({ param: { id: 'work-1' }, json: { expectedArtifactId: null, expectedHeadVersion: null, instructions: '' } })
void client.api.works[':id'].artifacts.outline.$put({ param: { id: 'work-1' }, json: { content: outlineDraft, expectedHeadVersion: 1 } })
void client.api.works[':id'].artifacts.outline.approve.$post({ param: { id: 'work-1' }, json: { expectedArtifactId: base.artifactId, expectedHeadVersion: base.version } })
void client.api.works[':id'].artifacts.setting.approve.$post({ param: { id: 'work-1' }, json: { content: settingReview, expectedHeadVersion: 1 } })
void client.api.works[':id'].advance.$post({ param: { id: 'work-1' } })
void client.api.works[':id'].chapters.start.$post({ param: { id: 'work-1' }, json: { chapter: 2, expectedPreviousProseId: 'prose-1', expectedPreviousProseVersion: 1 } })
void client.api.works[':id'].telemetry.$get({ param: { id: 'work-1' }, query: { requestId } })
void client.api.works[':id'].approve.$post({ param: { id: 'work-1' }, json: { kind: 'creative' } })
void client.api.works[':id'].artifacts[':kind'][':chapter'].versions[':version'].$get({
  param: { id: 'work-1', kind: 'beat', chapter: '1', version: '1' }, query: { artifactId: 'artifact-1' },
})
void client.api.works[':id'].artifacts.beat.approve.$post({ param: { id: 'work-1' }, json: { chapter: 1, expectedArtifactId: 'beat-1', expectedHeadVersion: 1, content: beatContent } })
void client.api.works[':id'].artifacts.beat.regenerate.$post({ param: { id: 'work-1' }, json: { chapter: 1, expectedArtifactId: 'beat-1', expectedHeadVersion: 1, content: beatContent, instructions: '' } })
void client.api.works[':id'].artifacts.beat.select.$post({ param: { id: 'work-1' }, json: { chapter: 1, expectedArtifactId: 'beat-1', expectedHeadVersion: 1, originalArtifactId: 'beat-0', originalVersion: 1, originalContent: beatContent, choice: 'new' } })
void client.api.works[':id'].artifacts.prose.approve.$post({ param: { id: 'work-1' }, json: { chapter: 1, expectedArtifactId: 'prose-1', expectedHeadVersion: 1, content: proseContent } })
void client.api.works[':id'].artifacts.prose.regenerate.$post({ param: { id: 'work-1' }, json: { chapter: 1, expectedArtifactId: 'prose-1', expectedHeadVersion: 1, content: proseContent, instructions: '' } })
void client.api.works[':id'].artifacts.prose.save.$post({ param: { id: 'work-1' }, json: { chapter: 1, expectedArtifactId: 'prose-1', expectedHeadVersion: 1, expectedHumanStatus: 'pending', content: proseContent } })
void client.api.works[':id']['agent-config'].$get({ param: { id: 'work-1' } })
void client.api.works[':id']['agent-config'].$put({ param: { id: 'work-1' }, json: { requestId, expectedRevision: 0, document: authorDocument } })
void client.api.works[':id']['agent-files'].$post({ param: { id: 'work-1' }, json: { requestId, kind: 'skill', text: 'skill' } })
void client.api.works[':id']['agent-files'][':fileId'].$get({ param: { id: 'work-1', fileId: 'file-1' } })
void client.api.works[':id']['bad-examples'].$post({ param: { id: 'work-1' }, json: { requestId, chapter: 1, sourceArtifactId: 'prose-1', sourceVersion: 1, sourceHash: 'a'.repeat(64), start: 0, end: 4, text: 'text', note: '' } })
void client.api.works[':id']['bad-examples'].$get({ param: { id: 'work-1' }, query: { chapter: '1', after: '2' } })
void client.api.works[':id']['bad-examples'][':sampleId'].$get({ param: { id: 'work-1', sampleId: 'sample-1' } })
void client.api.works[':id']['setting-extensions'][':requestId'].$get({ param: { id: 'work-1', requestId } })
void client.api.works[':id']['setting-extensions'].$post({ param: { id: 'work-1' }, json: { requestId, expectedBase: base, extension: { title: '扩展', items: [{ title: '条目', content: '内容' }] } } })
void client.api.works[':id']['setting-extensions'][':requestId'].approve.$post({ param: { id: 'work-1', requestId }, json: { requestId, expectedBase: base } })
void client.api.works[':id']['setting-extensions'][':requestId'].cancel.$post({ param: { id: 'work-1', requestId }, json: { requestId, expectedBase: base } })

type IsAny<T> = 0 extends (1 & T) ? true : false
type Assert<T extends true> = T
type _AppTypeIsNotAny = Assert<IsAny<AppType> extends false ? true : false>
type _AppTypeHasRoutes = Assert<keyof AppType extends never ? false : true>
type Equal<A, B> = [A] extends [B] ? [B] extends [A] ? true : false : false
type Input<F> = F extends (...args: infer Args) => infer _Result
  ? Args extends [infer First, ...infer _Rest] ? First : never
  : never
type NoInput = {} | undefined
type BadExampleWire = Omit<BadExampleRequest, 'note'> & { note?: string }
type RpcClient = typeof client
type Works = RpcClient['api']['works']
type Work = Works[':id']
type Artifacts = Work['artifacts']
type Creative = Artifacts['creative']
type Outline = Artifacts['outline']
type Setting = Artifacts['setting']
type Beat = Artifacts['beat']
type Prose = Artifacts['prose']
type AuthorConfig = Work['agent-config']
type AgentFiles = Work['agent-files']
type BadExamples = Work['bad-examples']
type Extensions = Work['setting-extensions']
type NoInputKeys<F> = keyof NonNullable<Input<F>>
type _ConfigInput = Assert<Input<RpcClient['api']['config']['$get']> extends NoInput ? true : false>
type _HealthInput = Assert<Input<RpcClient['api']['health']['$get']> extends NoInput ? true : false>
type _WorksListInput = Assert<Input<Works['$get']> extends NoInput ? true : false>
type _WorksCreateInput = Assert<Equal<Input<Works['$post']>, { json: WorkCreateRequest }>>
type _WorkViewInput = Assert<Equal<Input<Works[':id']['$get']>, { param: { id: string } }>>
type _CreativeDraftInput = Assert<Equal<Input<Works[':id']['artifacts']['creative']['$put']>, { param: { id: string }; json: CreativeDraftRequest }>>
type _CreativeSelectInput = Assert<Equal<Input<Creative['select']['$post']>, { param: { id: string }; json: SelectCreativeRequest }>>
type _CreativeRegenerateInput = Assert<Equal<Input<Creative['regenerate']['$post']>, { param: { id: string }; json: CreativeRegenerateRequest }>>
type _OutlineDraftInput = Assert<Equal<Input<Outline['$put']>, { param: { id: string }; json: OutlineDraftRequest }>>
type _OutlineApproveInput = Assert<Equal<Input<Outline['approve']['$post']>, { param: { id: string }; json: OutlineApprovalRequest }>>
type _SettingApproveInput = Assert<Equal<Input<Setting['approve']['$post']>, { param: { id: string }; json: SettingApproveRequest }>>
type _AdvanceInput = Assert<Equal<Input<Work['advance']['$post']>, { param: { id: string } }>>
type _StartChapterInput = Assert<Equal<Input<Work['chapters']['start']['$post']>, { param: { id: string }; json: StartChapterRequest }>>
type _TelemetryInput = Assert<Equal<Input<Work['telemetry']['$get']>, { param: { id: string }; query: { requestId?: string; attemptId?: string } }>>
type _ApproveInput = Assert<Equal<Input<Work['approve']['$post']>, { param: { id: string }; json: { kind: 'caption' | 'creative' | 'outline' | 'setting' | 'beat' | 'prose'; chapter?: number } }>>
type _HistoryInput = Assert<Equal<Input<Artifacts[':kind'][':chapter']['versions'][':version']['$get']>, { param: { id: string; kind: string; chapter: string; version: string }; query: { artifactId: string } }>>
type _BeatApproveInput = Assert<Equal<Input<Beat['approve']['$post']>, { param: { id: string }; json: BeatApproveRequest }>>
type _BeatRegenerateInput = Assert<Equal<Input<Beat['regenerate']['$post']>, { param: { id: string }; json: BeatRegenerateRequest }>>
type _BeatSelectInput = Assert<Equal<Input<Beat['select']['$post']>, { param: { id: string }; json: BeatVariantSelectionRequest }>>
type _ProseApproveInput = Assert<Equal<Input<Prose['approve']['$post']>, { param: { id: string }; json: ProseApproveRequest }>>
type _ProseRegenerateInput = Assert<Equal<Input<Prose['regenerate']['$post']>, { param: { id: string }; json: ProseRegenerateRequest }>>
type _ProseSaveInput = Assert<Equal<Input<Prose['save']['$post']>, { param: { id: string }; json: ProseSaveRequest }>>
type _ConfigGetInput = Assert<Equal<Input<AuthorConfig['$get']>, { param: { id: string } }>>
type _ConfigSaveInput = Assert<Equal<Input<AuthorConfig['$put']>, { param: { id: string }; json: AuthorConfigSave }>>
type _FileUploadInput = Assert<Equal<Input<AgentFiles['$post']>, { param: { id: string }; json: AgentFileUpload }>>
type _FileReadInput = Assert<Equal<Input<AgentFiles[':fileId']['$get']>, { param: { id: string; fileId: string } }>>
type _BadExampleWriteInput = Assert<Equal<NonNullable<Input<BadExamples['$post']>>['json'], BadExampleWire>>
type _BadExampleListInput = Assert<Equal<Input<BadExamples['$get']>, { param: { id: string }; query: { chapter?: string; after?: string } }>>
type _BadExampleReadInput = Assert<Equal<Input<BadExamples[':sampleId']['$get']>, { param: { id: string; sampleId: string } }>>
type _ExtensionReadInput = Assert<Equal<Input<Extensions[':requestId']['$get']>, { param: { id: string; requestId: string } }>>
type _ExtensionProposeInput = Assert<Equal<Input<Extensions['$post']>, { param: { id: string }; json: SettingExtensionProposeRequest }>>
type _ExtensionActionInput = Assert<Equal<Input<Extensions[':requestId']['approve']['$post']>, { param: { id: string; requestId: string }; json: SettingExtensionActionRequest }>>
type _ExtensionCancelInput = Assert<Equal<Input<Extensions[':requestId']['cancel']['$post']>, { param: { id: string; requestId: string }; json: SettingExtensionActionRequest }>>
