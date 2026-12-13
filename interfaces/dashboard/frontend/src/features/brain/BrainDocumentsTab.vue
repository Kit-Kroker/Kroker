<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { DiffView, PrincipalAvatar } from '@kroker/ui'
import { dataPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { decodeClassB } from '../../shared/classB'
import { parseUnifiedDiff } from './diffUtils'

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
}>()

const auth = useAuthStore()
const ui = useUiStore()

const docs = ref<DocumentSummary[]>([])
const selectedDocId = ref<string | null>(null)
const docDetail = ref<BrainDocument | null>(null)
const docEtag = ref<string>('"0"')
const versions = ref<Version[]>([])
const loadingDocs = ref(false)
const loadingDetail = ref(false)
const error = ref<string | null>(null)

const editing = ref(false)
const editNote = ref('')
const editText = ref('')
const saving = ref(false)
const revertBusyId = ref<string | null>(null)

const selectedSummary = computed(() => docs.value.find((d) => d.id === selectedDocId.value) ?? null)

function avatarKind(kind: string): 'person' | 'kroker' | 'agent' {
  if (kind === 'agent_session' || kind === 'agent') return 'agent'
  if (kind === 'kroker') return 'kroker'
  return 'person'
}

function nextIdempotencyKey(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}_${crypto.randomUUID()}`
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

async function loadDocuments(): Promise<void> {
  if (!props.space) {
    docs.value = []
    selectedDocId.value = null
    docDetail.value = null
    versions.value = []
    return
  }
  loadingDocs.value = true
  error.value = null
  try {
    await auth.ensureGatewayToken()
    const res = await dataPlane.GET('/brain/spaces/{space_id}/documents', {
      params: { path: { space_id: props.space.id } },
    })
    if (!res.response.ok || !res.data) {
      error.value = res.error?.detail ?? res.error?.title ?? 'Could not load documents'
      docs.value = []
      selectedDocId.value = null
      return
    }
    docs.value = res.data.items
    selectedDocId.value = res.data.items[0]?.id ?? null
  } finally {
    loadingDocs.value = false
  }
}

async function loadDocumentDetail(): Promise<void> {
  const docId = selectedDocId.value
  if (!docId) {
    docDetail.value = null
    versions.value = []
    return
  }
  loadingDetail.value = true
  error.value = null
  try {
    await auth.ensureGatewayToken()
    const [docRes, verRes] = await Promise.all([
      dataPlane.GET('/brain/documents/{doc_id}', {
        params: { path: { doc_id: docId } },
      }),
      dataPlane.GET('/brain/documents/{doc_id}/versions', {
        params: { path: { doc_id: docId }, query: { author: props.authorFilter } },
      }),
    ])
    if (docRes.response.ok && docRes.data) {
      docDetail.value = docRes.data
      docEtag.value = docRes.response.headers.get('etag') ?? docRes.data.etag
      editText.value = docRes.data.body
    } else {
      docDetail.value = null
      error.value = docRes.error?.detail ?? docRes.error?.title ?? 'Could not load document'
    }

    if (verRes.response.ok && verRes.data) {
      versions.value = verRes.data.items
    } else {
      versions.value = []
    }
  } finally {
    loadingDetail.value = false
  }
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
    <aside class="docs-list-panel">
      <h3 class="subhead">Documents</h3>
      <p v-if="loadingDocs" class="muted">Loading documents…</p>
      <p v-else-if="docs.length === 0" class="muted" data-testid="brain-docs-empty">
        No documents in this space.
      </p>
      <ul v-else class="doc-list">
        <li v-for="doc in docs" :key="doc.id">
          <button
            type="button"
            class="doc-item"
            :class="{ active: doc.id === selectedDocId }"
            :data-testid="`brain-doc-${doc.id}`"
            @click="selectedDocId = doc.id"
          >
            <span class="doc-path">{{ decodeClassB(doc.path) }}</span>
            <span class="doc-ver">v{{ doc.current_version.number }}</span>
          </button>
        </li>
      </ul>
    </aside>

    <section class="doc-detail-panel">
      <p v-if="error" class="err" data-testid="brain-docs-error">{{ error }}</p>
      <p v-if="loadingDetail" class="muted">Loading document…</p>
      <p v-else-if="!docDetail && !selectedSummary" class="muted">Select a document to read.</p>
      <template v-else-if="docDetail">
        <header class="doc-head">
          <div>
            <h3 class="doc-title" data-testid="brain-doc-title">
              {{ decodeClassB(docDetail.path) }}
            </h3>
            <span class="muted">
              {{ docDetail.space.name }}
              <template v-if="docDetail.space.protected"> · Protected 🔒</template>
              · v{{ docDetail.current_version.number }}
            </span>
          </div>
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

        <pre v-else class="doc-body" data-testid="brain-doc-body">{{
          decodeClassB(docDetail.body)
        }}</pre>

        <div class="versions-section">
          <h4 class="subhead">Version history ({{ versions.length }})</h4>
          <ul class="version-list">
            <li
              v-for="ver in versions"
              :key="ver.id"
              class="version-card"
              :class="{ 'has-flags': ver.flags.length > 0 }"
              :data-testid="`brain-version-${ver.id}`"
            >
              <div class="version-top">
                <div class="version-author">
                  <strong>v{{ ver.number }}</strong>
                  <PrincipalAvatar
                    :kind="avatarKind(ver.author.kind)"
                    :name="ver.author.display_name ?? ver.author.id"
                    :id="ver.author.id"
                    size="sm"
                  />
                  <span class="muted">{{ ver.created_at }}</span>
                </div>

                <div v-if="canMutate && !ver.reverted_by" class="version-actions">
                  <button
                    type="button"
                    class="btn-secondary"
                    :disabled="revertBusyId === ver.id"
                    :data-testid="`revert-version-${ver.id}`"
                    @click="revertVersion(ver)"
                  >
                    {{
                      docDetail.space.protected && !isProjectOwner
                        ? 'Ask the Owner to revert'
                        : 'Revert this edit'
                    }}
                  </button>
                  <button
                    v-if="
                      ver.author.kind === 'agent_session' &&
                      (!docDetail.space.protected || isProjectOwner)
                    "
                    type="button"
                    class="btn-secondary"
                    :disabled="revertBusyId === ver.author.id"
                    :data-testid="`revert-session-${ver.author.id}`"
                    @click="revertSession(ver.author.id, ver.author.display_name ?? ver.author.id)"
                  >
                    Revert everything by {{ ver.author.display_name ?? ver.author.id }}
                  </button>
                </div>
              </div>

              <p class="version-note">{{ decodeClassB(ver.note) }}</p>

              <div v-if="ver.flags.length > 0" class="flag-row" data-testid="version-flags">
                <span v-for="flag in ver.flags" :key="flag" class="flag-chip">{{ flag }}</span>
              </div>

              <p v-if="ver.reverted_by" class="reverted-note" data-testid="version-reverted">
                Reverted by {{ ver.reverted_by.display_name ?? ver.reverted_by.id }}
              </p>

              <DiffView
                v-if="ver.diff"
                :path="docDetail.path"
                :lines="parseUnifiedDiff(ver.diff)"
              />
            </li>
          </ul>
        </div>
      </template>
    </section>
  </div>
</template>

<style scoped>
.docs-layout {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  gap: var(--space-4);
  align-items: start;
}

@media (max-width: 900px) {
  .docs-layout {
    grid-template-columns: 1fr;
  }
}

.docs-list-panel,
.doc-detail-panel {
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.subhead {
  margin: 0;
  font-size: var(--text-sm);
}

.doc-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.doc-item {
  width: 100%;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
  padding: 6px 8px;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-primary);
  font-size: var(--text-xs);
  text-align: left;
  cursor: pointer;
}

.doc-item.active {
  border-color: var(--line-strong);
  background: var(--ground-canvas);
}

.doc-path {
  font-family: var(--font-mono);
  word-break: break-all;
}

.doc-ver {
  color: var(--ink-secondary);
}

.doc-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-3);
}

.doc-title {
  margin: 0;
  font-size: var(--text-base);
  font-family: var(--font-mono);
}

.doc-body {
  margin: 0;
  padding: var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  white-space: pre-wrap;
  font-family: var(--font-sans);
  font-size: var(--text-sm);
}

.editor-box {
  display: flex;
  flex-direction: column;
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

.editor-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
}

.versions-section {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.version-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.version-card {
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.version-card.has-flags {
  border-color: var(--status-waiting);
}

.version-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.version-author,
.version-actions {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.version-note,
.reverted-note {
  margin: 0;
  font-size: var(--text-xs);
}

.reverted-note {
  color: var(--ink-secondary);
}

.flag-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
}

.flag-chip {
  padding: 2px 6px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--status-waiting);
  color: var(--status-waiting);
  font-size: var(--text-xs);
}

.btn-primary {
  padding: 6px 12px;
  border: 0;
  border-radius: var(--radius-sm);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-size: var(--text-xs);
  cursor: pointer;
}

.btn-secondary {
  padding: 4px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-primary);
  font-size: var(--text-xs);
  cursor: pointer;
}

.muted {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.err {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--status-failed);
}
</style>
