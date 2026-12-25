<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed, onMounted, ref } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import ConnectModal from './ConnectModal.vue'
import {
  connectionMeta,
  integrationGroups,
  statusOf,
  type IntegrationCard,
} from './company.adapter'

type Connection = components['schemas']['Connection']
type Person = components['schemas']['Person']

defineProps<{ canManage: boolean }>()

const connections = ref<Connection[] | null>(null)
const complete = ref(false)
const people = ref<Person[]>([])
const failed = ref(false)
const opened = ref<{ kind: string; name: string; group: string; id: string | null } | null>(null)
let round = 0

const groups = computed(() =>
  connections.value
    ? integrationGroups(connections.value, complete.value).filter((g) => g.cards.length)
    : [],
)
const openedConnection = computed(
  () => connections.value?.find((c) => c.id === opened.value?.id) ?? null,
)

async function load(): Promise<void> {
  const mine = ++round
  try {
    const { data, response } = await controlPlane.GET('/connections')
    if (mine !== round) return
    if (response.ok && data) {
      connections.value = data.items
      complete.value = data.page.next_cursor === null
      failed.value = false
    } else failed.value = true
  } catch {
    if (mine === round) failed.value = true
  }
}

// Names only: without the directory a card reads the connector's id.
async function loadPeople(): Promise<void> {
  try {
    const { data, response } = await controlPlane.GET('/people')
    if (response.ok && data) people.value = data.items
  } catch {
    people.value = []
  }
}

function open(card: IntegrationCard, group: string): void {
  opened.value = {
    kind: card.kind,
    name: card.name,
    group,
    id: card.connection?.id ?? null,
  }
}

function saved(next: Connection): void {
  connections.value = connections.value?.map((c) => (c.id === next.id ? next : c)) ?? null
  void load()
}

onMounted(() => {
  void load()
  void loadPeople()
})
</script>

<template>
  <section class="integrations" data-testid="settings-integrations">
    <p class="s-note" data-testid="integrations-note">
      Owners connect · project leads bind what is connected to their project · every change is a
      policy diff in the audit log.
    </p>
    <StateNote kind="error" v-if="failed" data-testid="integrations-error">
      The integrations could not be loaded.
    </StateNote>
    <StateNote kind="loading" v-else-if="!connections">Loading integrations…</StateNote>
    <template v-else>
      <div v-for="g in groups" :key="g.id" :data-testid="`integrations-group-${g.id}`">
        <div class="group-head">
          <h2 class="s-title">{{ g.label }}</h2>
          <span class="s-note">{{ g.desc }}</span>
        </div>
        <div class="grid">
          <article
            v-for="card in g.cards"
            :key="card.connection?.id ?? card.kind"
            class="s-card conn"
            :class="{ 'is-attention': card.connection?.status === 'needs_attention' }"
            :data-testid="
              card.connection ? `connection-card-${card.connection.id}` : `integration-${card.kind}`
            "
          >
            <div class="top">
              <span class="name">{{ card.name }}</span>
              <span
                class="status"
                data-testid="card-status"
                :data-tone="statusOf(card.connection).tone"
              >
                {{ statusOf(card.connection).text }}
              </span>
            </div>
            <div v-if="card.connection" class="detail">{{ card.connection.detail }}</div>
            <div class="bottom">
              <span class="meta">
                {{ card.connection ? connectionMeta(card.connection, people) : '' }}
              </span>
              <button
                v-if="canManage"
                type="button"
                class="s-btn"
                :class="{ 's-btn-primary': statusOf(card.connection).action === 'Connect' }"
                :data-testid="`card-action-${card.connection?.id ?? card.kind}`"
                :aria-label="`${statusOf(card.connection).action} ${card.name}`"
                @click="open(card, g.label)"
              >
                {{ statusOf(card.connection).action }}
              </button>
            </div>
          </article>
        </div>
      </div>
    </template>
    <ConnectModal
      v-if="opened"
      :kind="opened.kind"
      :name="opened.name"
      :group="opened.group"
      :connection="openedConnection"
      @close="opened = null"
      @requested="load"
      @saved="saved"
      @reload="load"
    />
  </section>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.integrations {
  max-width: 1240px;
  display: flex;
  flex-direction: column;
  gap: 22px;
}

.group-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px;
  margin-bottom: 8px;
}

.group-head .s-title {
  margin: 0;
}

.grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.conn {
  min-width: 0;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.conn.is-attention {
  border-color: var(--status-waiting);
}

.top,
.bottom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.bottom {
  margin-top: auto;
}

.name {
  min-width: 0;
  font-size: var(--text-14);
  font-weight: 600;
  overflow-wrap: anywhere;
}

.status {
  flex: none;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ink-muted);
}

.status[data-tone='done'] {
  color: var(--status-done);
}

.status[data-tone='waiting'] {
  color: var(--status-waiting);
}

.detail {
  font-size: var(--text-sm);
  line-height: 1.45;
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}

.meta {
  min-width: 0;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
</style>
