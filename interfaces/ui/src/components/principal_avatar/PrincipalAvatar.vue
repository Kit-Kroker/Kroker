<script setup lang="ts">
import { computed } from 'vue'

export type PrincipalKind = 'person' | 'kroker' | 'agent'
export type PrincipalAvatarSize = 'sm' | 'md'

const props = withDefaults(
  defineProps<{
    kind: PrincipalKind | string
    name: string
    id?: string
    onBehalfOf?: string
    size?: PrincipalAvatarSize
    showLabel?: boolean
  }>(),
  {
    size: 'md',
    showLabel: true,
  },
)

const knownKind = computed<'person' | 'kroker' | 'agent' | 'unknown'>(() => {
  if (props.kind === 'person' || props.kind === 'kroker' || props.kind === 'agent') {
    return props.kind
  }
  return 'unknown'
})

const markText = computed(() => {
  if (knownKind.value === 'kroker') return 'K'
  if (knownKind.value === 'agent') return 'A'
  if (knownKind.value === 'unknown') return '?'
  const trimmed = props.name.trim()
  if (!trimmed) return '?'
  const parts = trimmed.split(/\s+/)
  if (parts.length >= 2) {
    return `${parts[0][0] ?? ''}${parts[parts.length - 1][0] ?? ''}`.toUpperCase()
  }
  return trimmed.slice(0, 2).toUpperCase()
})

const primaryLabel = computed(() => {
  if (knownKind.value === 'agent') return props.id ?? props.name
  return props.name
})

const ariaSummary = computed(() => {
  const parts = [primaryLabel.value]
  if (knownKind.value === 'agent') {
    parts.push('agent')
    if (props.onBehalfOf) parts.push(`on behalf of ${props.onBehalfOf}`)
  } else if (knownKind.value === 'unknown') {
    parts.push(props.kind)
  }
  return parts.join(' · ')
})
</script>

<template>
  <span
    class="cmp-principal-avatar"
    :class="[`cmp-principal-avatar-${knownKind}`, `cmp-principal-avatar-${size}`]"
    :title="ariaSummary"
    :aria-label="showLabel ? undefined : ariaSummary"
  >
    <span class="mark" aria-hidden="true">{{ markText }}</span>
    <span v-if="showLabel" class="meta">
      <span class="name" :class="{ 'is-mono': knownKind === 'agent' }">{{ primaryLabel }}</span>
      <span v-if="knownKind === 'agent'" class="chip">agent</span>
      <span v-else-if="knownKind === 'unknown'" class="chip">{{ kind }}</span>
      <span v-if="knownKind === 'agent' && onBehalfOf" class="behalf">
        on behalf of {{ onBehalfOf }}
      </span>
    </span>
  </span>
</template>

<style scoped>
.cmp-principal-avatar {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  font-family: var(--font-sans);
  color: var(--ink-primary);
  min-width: 0;
}

.mark {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  font-weight: 600;
  line-height: 1;
  user-select: none;
}

.cmp-principal-avatar-sm .mark {
  width: 20px;
  height: 20px;
  font-size: 10px;
}

.cmp-principal-avatar-md .mark {
  width: 24px;
  height: 24px;
  font-size: var(--text-xs);
}

.cmp-principal-avatar-person .mark {
  border-radius: 999px;
  background: var(--ground-raised);
  border: 1px solid var(--line-strong);
  color: var(--ink-primary);
}

.cmp-principal-avatar-kroker .mark {
  border-radius: var(--radius-sm);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-family: var(--font-mono);
}

.cmp-principal-avatar-agent .mark {
  border-radius: var(--radius-sm);
  border: 1px dashed var(--line-strong);
  background: var(--ground-canvas);
  color: var(--ink-secondary);
  font-family: var(--font-mono);
}

.cmp-principal-avatar-unknown .mark {
  border-radius: var(--radius-sm);
  border: 1px solid var(--line);
  background: var(--ground-canvas);
  color: var(--ink-muted);
}

.meta {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  min-width: 0;
}

.name {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--ink-primary);
  white-space: nowrap;
}

.name.is-mono {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.chip {
  display: inline-flex;
  align-items: center;
  padding: 1px 5px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  font-family: var(--font-mono);
  font-size: 10px;
  color: var(--ink-secondary);
  white-space: nowrap;
}

.behalf {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
  white-space: nowrap;
}
</style>
