<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, ref, watch } from 'vue'
import { dataPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { decodeClassB } from '../../shared/classB'
import { bodyLines, roleRows, spaceRule } from './brain.adapter'
import SpaceList from './SpaceList.vue'
import VersionHistory from './VersionHistory.vue'

type BrainSpace = components['schemas']['BrainSpace']
type DocumentSummary = DataPlaneComponents['schemas']['DocumentSummary']
type BrainDocument = DataPlaneComponents['schemas']['Document']
type Version = DataPlaneComponents['schemas']['Version']
type AuthorFilter = 'everyone' | 'people' | 'agents' | 'kroker'

const props = defineProps<{
  space: BrainSpace | null
  authorFilter: AuthorFilter
  canMutate: boolean
  isProjectOwner: boolean
  spaces: BrainSpace[]
}>()
defineEmits<{ 'select-space': [id: string] }>()

const auth = useAuthStore()
const ui = useUiStore()

const docs = ref<DocumentSummary[]>([])
const selectedDocId = ref<string | null>(null)
const docDetail = ref<BrainDocument | null>(null)
const docEtag = ref<string>('"0"')
const versions = ref<Version[]>([])
// The current version's flags must not depend on the author filter.
const currentVersion = ref<Version | undefined>(undefined)
const versionsError = ref<string | null>(null)
const docCounts = ref<Record<string, number>>({})
const now = ref(new Date())
const loadingDocs = ref(false)
const loadingDetail = ref(false)
const error = ref<string | null>(null)

const editing = ref(false)
const editNote = ref('')
const editText = ref('')
const saving = ref(false)
const revertBusyId = ref<string | null>(null)

const selectedSummary = computed(() => docs.value.find((d) => d.id === selectedDocId.value) ?? null)
const lines = computed(() =>
  docDetail.value ? bodyLines(docDetail.value.body, currentVersion.value) : [],
)
const flagged = computed(() => (currentVersion.value?.flags.length ?? 0) > 0)
const ownerNeeded = computed(() => !!docDetail.value?.space.protected && !props.isProjectOwner)
const fileName = (path: string) => decodeClassB(path).split('/').pop() ?? ''

function nextIdempotencyKey(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}_${crypto.randomUUID()}`
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

async function loadDocuments(): Promise<void> {
  const spaceId = props.space?.id
  docs.value = []
  selectedDocId.value = null
  docDetail.value = null
  error.value = null
  loadingDocs.value = !!spaceId
  if (!spaceId) return
  try {
    await auth.ensureGatewayToken()
    const res = await dataPlane.GET('/brain/spaces/{space_id}/documents', {
      params: { path: { space_id: spaceId } },
    })
    if (spaceId !== props.space?.id) return
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? res.error?.title ?? 'Could not load documents'
      return
    }
    docs.value = res.data.items
    docCounts.value = { ...docCounts.value, [spaceId]: res.data.items.length }
    selectedDocId.value = res.data.items[0]?.id ?? null
  } catch {
    if (spaceId === props.space?.id) error.value = 'Could not load documents'
  } finally {
    if (spaceId === props.space?.id) loadingDocs.value = false
  }
}

// Each read is numbered: only the newest one lands.
let detailRead = 0

async function loadDocumentDetail(): Promise<void> {
  const read = ++detailRead
  const docId = selectedDocId.value
  const author = props.authorFilter
  if (!docId) {
    docDetail.value = null
    versions.value = []
    currentVersion.value = undefined
    loadingDetail.value = false
    return
  }
  loadingDetail.value = true
  error.value = null
  versionsError.value = null
  try {
    await readDocument(docId, author, read)
  } catch {
    if (read !== detailRead) return
    docDetail.value = null
    versions.value = []
    currentVersion.value = undefined
    error.value = 'Could not load document'
  } finally {
    if (read === detailRead) loadingDetail.value = false
  }
}

async function readDocument(docId: string, author: AuthorFilter, read: number): Promise<void> {
  await auth.ensureGatewayToken()
  const history = (filter: AuthorFilter) =>
    dataPlane.GET('/brain/documents/{doc_id}/versions', {
      params: { path: { doc_id: docId }, query: { author: filter } },
    })
  // The flags read goes first; with no filter one read serves both.
  const unfiltered = author === 'everyone' ? null : history('everyone')
  const shown = history(author)
  const [docRes, verRes, allRes] = await Promise.all([
    dataPlane.GET('/brain/documents/{doc_id}', { params: { path: { doc_id: docId } } }),
    shown,
    unfiltered ?? shown,
  ])
  if (read !== detailRead) return
  now.value = new Date()
  if (docRes.response.ok && docRes.data) {
    docDetail.value = docRes.data
    docEtag.value = docRes.response.headers.get('etag') ?? docRes.data.etag
    editText.value = docRes.data.body
  } else {
    docDetail.value = null
    error.value = docRes.error?.detail ?? docRes.error?.title ?? 'Could not load document'
  }
  versions.value = verRes.response.ok && verRes.data ? verRes.data.items : []
  if (!verRes.response.ok) versionsError.value = 'The version history could not be loaded.'
  const current = docRes.data?.current_version.id
  currentVersion.value = allRes.data?.items.find((v) => v.id === current)
}

function startEdit(): void {
  if (!docDetail.value || !props.canMutate) return
  editNote.value = ''
  editText.value = docDetail.value.body
  editing.value = true
}

async function saveEdit(): Promise<void> {
  if (!docDetail.value || !props.canMutate) return
  if (!editNote.value.trim()) {
    error.value = 'Add a note describing this edit.'
    return
  }
  saving.value = true
  error.value = null
  try {
    await auth.ensureGatewayToken()
    const res = await dataPlane.PUT('/brain/documents/{doc_id}', {
      params: {
        path: { doc_id: docDetail.value.id },
        header: { 'If-Match': docEtag.value },
      },
      body: {
        note: editNote.value.trim(),
        text: editText.value,
      },
    })
    if (res.response.status === 412) {
      error.value = 'Document changed elsewhere (stale ETag). Reloaded latest version.'
      await loadDocumentDetail()
      return
    }
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? res.error?.title ?? 'Could not save document'
      return
    }
    editing.value = false
    ui.toast(`Saved v${res.data.number}`, 'done')
    await loadDocumentDetail()
  } finally {
    saving.value = false
  }
}

async function revertVersion(version: Version): Promise<void> {
  if (!props.canMutate || !docDetail.value) return
  revertBusyId.value = version.id
  error.value = null
  try {
    await auth.ensureGatewayToken()
    if (docDetail.value.space.protected && !props.isProjectOwner) {
      const res = await dataPlane.POST('/brain/versions/{version_id}/revert-request', {
        params: {
          path: { version_id: version.id },
          header: { 'Idempotency-Key': nextIdempotencyKey('revreq') },
        },
      })
      if (res.response.ok && res.data) {
        ui.toast(`Asked Owner to revert (${res.data.id})`, 'done')
      } else {
        error.value = res.error?.detail ?? 'Could not request Owner revert'
      }
      return
    }

    const res = await dataPlane.POST('/brain/versions/{version_id}/revert', {
      params: {
        path: { version_id: version.id },
        header: { 'Idempotency-Key': nextIdempotencyKey('revver') },
      },
    })
    if (res.response.ok && res.data) {
      ui.toast(`Reverted v${version.number} in v${res.data.number}`, 'done')
      await loadDocumentDetail()
    } else {
      error.value = res.error?.detail ?? 'Could not revert edit'
    }
  } finally {
    revertBusyId.value = null
  }
}

async function revertSession(sessionId: string, label: string): Promise<void> {
  if (!props.canMutate) return
  revertBusyId.value = sessionId
  error.value = null
  try {
    await auth.ensureGatewayToken()
    const res = await dataPlane.POST('/brain/sessions/{session_id}/revert', {
      params: {
        path: { session_id: sessionId },
        header: { 'Idempotency-Key': nextIdempotencyKey('revses') },
      },
    })
    if (res.response.ok && res.data) {
      ui.toast(`Reverted ${res.data.count} edits by ${label}`, 'done')
      await loadDocumentDetail()
    } else {
      error.value = res.error?.detail ?? 'Could not revert session edits'
    }
  } finally {
    revertBusyId.value = null
  }
}

watch(
  () => props.space?.id,
  () => {
    editing.value = false
    void loadDocuments()
  },
  { immediate: true },
)

watch([selectedDocId, () => props.authorFilter], () => {
  editing.value = false
  void loadDocumentDetail()
})
</script>

<template>
  <div class="docs-layout" data-testid="brain-documents-tab">
    <SpaceList
      :spaces="spaces"
      :selected-id="space?.id ?? null"
      :doc-counts="docCounts"
      @select="$emit('select-space', $event)"
    />

    <aside class="space-panel" data-testid="brain-space-panel">
      <template v-if="space">
        <div class="space-head">
          <h2 class="space-name">{{ space.name }}</h2>
          <span class="fine">{{ spaceRule(space) }}</span>
        </div>
        <div class="roles">
          <span class="fine">Agent roles in this space</span>
          <span
            v-for="row in roleRows(space)"
            :key="row.role"
            class="role"
            :data-testid="`space-role-${row.role}`"
          >
            <span class="role-name">{{ row.role }}</span>
            <span :class="{ 'role-write': row.value === 'write' }">{{ row.value }}</span>
          </span>
        </div>
      </template>
      <StateNote kind="loading" v-if="loadingDocs">Loading documents…</StateNote>
      <StateNote kind="empty" v-else-if="docs.length === 0" data-testid="brain-docs-empty">
        No documents in this space.
      </StateNote>
      <div v-else class="doc-list">
        <button
          v-for="doc in docs"
          :key="doc.id"
          type="button"
          class="doc-item"
          :aria-pressed="doc.id === selectedDocId"
          :data-testid="`brain-doc-${doc.id}`"
          @click="selectedDocId = doc.id"
        >
          <span class="doc-name">
            <span>{{ fileName(doc.path) }}</span>
            <span
              v-if="doc.id === selectedDocId && flagged"
              class="doc-flag"
              data-testid="doc-flag"
              aria-label="flagged"
            >
              ⚑
            </span>
          </span>
          <span class="doc-path">{{ decodeClassB(doc.path) }}</span>
        </button>
      </div>
    </aside>

    <section class="document" data-testid="brain-document">
      <StateNote kind="error" v-if="error" data-testid="brain-docs-error">{{ error }}</StateNote>
      <StateNote kind="loading" v-if="loadingDetail">Loading document…</StateNote>
      <StateNote kind="empty" v-else-if="!docDetail && !selectedSummary"
        >Select a document to read.</StateNote
      >
      <template v-else-if="docDetail">
        <header class="doc-head">
          <h2 class="doc-title" data-testid="brain-doc-title">{{ fileName(docDetail.path) }}</h2>
          <span class="doc-meta" data-testid="brain-doc-path">
            {{ decodeClassB(docDetail.path) }} · v{{ docDetail.current_version.number }}
          </span>
          <button
            v-if="canMutate && !editing"
            type="button"
            class="btn-secondary"
            data-testid="brain-edit-btn"
            @click="startEdit"
          >
            Edit document
          </button>
        </header>

        <form v-if="editing && canMutate" class="editor-box" @submit.prevent="saveEdit">
          <input
            v-model="editNote"
            type="text"
            class="input"
            placeholder="Note explaining this edit"
            data-testid="brain-edit-note"
          />
          <textarea v-model="editText" rows="6" class="input" data-testid="brain-edit-text" />
          <div class="editor-actions">
            <button type="button" class="btn-secondary" @click="editing = false">Cancel</button>
            <button
              type="submit"
              class="btn-primary"
              :disabled="saving"
              data-testid="brain-edit-save"
            >
              {{ saving ? 'Saving…' : 'Save version' }}
            </button>
          </div>
        </form>

        <div v-else class="doc-body" data-testid="brain-doc-body">
          <span
            v-for="(line, i) in lines"
            :key="i"
            class="doc-line"
            data-testid="doc-line"
            :data-flagged="line.flagged"
            >{{ line.text }}</span
          >
        </div>

        <StateNote kind="error" v-if="versionsError">{{ versionsError }}</StateNote>
        <VersionHistory
          v-else
          :versions="versions"
          :can-mutate="canMutate"
          :owner-needed="ownerNeeded"
          :busy-id="revertBusyId"
          :now="now"
          @revert="revertVersion"
          @revert-session="
            revertSession($event.author.id, $event.author.display_name ?? $event.author.id)
          "
        />
      </template>
    </section>
  </div>
</template>

<style scoped>
.docs-layout {
  flex: 1;
  min-height: 0;
  display: flex;
}

.space-panel {
  box-sizing: border-box;
  flex: none;
  width: 280px;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px 14px 20px;
  border-right: 1px solid var(--line);
}

.space-head {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.space-name {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 600;
}

.fine {
  margin: 0;
  font-size: var(--text-xs);
  line-height: 1.45;
  color: var(--ink-muted);
}

.roles {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 9px 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-shell);
}

.role {
  display: flex;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.role-name {
  flex: 1;
  font-family: var(--font-mono);
  color: var(--ink-secondary);
}

.role-write {
  color: var(--ink-primary);
}

.doc-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.doc-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 7px 8px;
  border: none;
  border-radius: var(--radius-7);
  background: none;
  color: var(--ink-primary);
  font: inherit;
  text-align: left;
  overflow-wrap: anywhere;
  cursor: pointer;
}

.doc-item[aria-pressed='true'] {
  background: var(--ground-raised);
}

.doc-name {
  display: flex;
  justify-content: space-between;
  gap: 6px;
  font-size: var(--text-md);
}

.doc-flag {
  color: var(--status-waiting);
}

.doc-path,
.doc-meta {
  font-family: var(--font-mono);
  color: var(--ink-muted);
}

.doc-path {
  font-size: var(--text-10-5);
}

.doc-meta {
  font-size: var(--text-xs);
  overflow-wrap: anywhere;
}

.document {
  flex: 1;
  min-width: 0;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 18px 26px 28px;
}

.doc-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px;
}

.doc-title {
  margin: 0;
  font-size: var(--text-20);
  font-weight: 600;
}

.doc-head .btn-secondary {
  margin-left: auto;
}

.doc-body {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  background: var(--ground-shell);
}

.doc-line {
  min-height: 1.5em;
  font-size: var(--text-14);
  line-height: 1.5;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.doc-line[data-flagged='true'] {
  color: var(--status-waiting);
}

.editor-box {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.editor-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
}

.input {
  padding: 6px 8px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-sm);
}

.btn-primary,
.btn-secondary {
  padding: 4px 10px;
  border-radius: var(--radius-6);
  font: inherit;
  font-size: var(--text-xs);
  cursor: pointer;
}

.btn-primary {
  border: 0;
  background: var(--ink-primary);
  color: var(--ink-inverse);
}

.btn-secondary {
  border: 1px solid var(--line-strong);
  background: transparent;
  color: var(--ink-primary);
}
</style>
