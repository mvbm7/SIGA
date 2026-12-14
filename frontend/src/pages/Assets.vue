<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { ArrowLeft, ArrowRight, Building2, Plus, Search, Trash2 } from '@lucide/vue'
import { useRoute, useRouter } from 'vue-router'
import AssetFilters from '../components/AssetFilters.vue'
import PasswordField from '../components/PasswordField.vue'
import ReferenceForm from '../components/ReferenceForm.vue'
import { useSession } from '../stores/session'
import { api, query } from '../services/api'
import { money, number } from '../services/format'
import type { Asset, Reference, References } from '../types'

interface SectorSummary { id: number | null; nome: string; total: number; predio_id?: number | null }
const route = useRoute()
const router = useRouter()
const session = useSession()
const newSector = ref(false)
const showLocations = ref(false)
const locationError = ref('')
const inSector = computed(() => route.name === 'sector-assets')
const references = ref<References | null>(null)
const filters = ref({ categoria_id: '', setor_id: '', predio_id: '', estado_conservacao: '' })
const applied = ref({ ...filters.value, q: '' })
const search = ref('')
const order = ref('nome')
const direction = ref('asc')
let appliedOrder = 'nome'
let appliedDirection = 'asc'
const listQuery = computed(() => inSector.value
  ? { ...Object.fromEntries(Object.entries(applied.value).filter(([, value]) => value)),
    ordem: route.query.ordem, direcao: route.query.direcao }
  : applied.value)
async function searchAssets() {
  if (loading.value) return
  const next = { ...filters.value, q: search.value.trim(), ...(inSector.value ? {
    ordem: order.value === 'nome' ? '' : order.value, direcao: direction.value === 'asc' ? '' : direction.value,
  } : {}) }
  const location = { name: inSector.value ? 'sector-assets' : 'assets', params: route.params,
    query: Object.fromEntries(Object.entries(next).filter(([, value]) => value !== '')) }
  if (router.resolve(location).fullPath === route.fullPath) await load(1, true)
  else await router.push(location)
}
const hasFilters = computed(() => Boolean(search.value || Object.values(filters.value).some(Boolean)
  || order.value !== 'nome' || direction.value !== 'asc'))
async function clearFilters() {
  search.value = ''
  filters.value = { categoria_id: '', setor_id: '', predio_id: '', estado_conservacao: '' }
  order.value = 'nome'
  direction.value = 'asc'
  await searchAssets()
}
const page = ref(1)
const sectors = ref<SectorSummary[]>([])
const sectorGroups = computed(() => {
  const buildings = new Map(references.value?.predio_id.map(item => [item.id, item.nome]))
  const groups = new Map<number | null, SectorSummary[]>()
  for (const sector of sectors.value) {
    const id = sector.predio_id ?? null
    const group = groups.get(id)
    if (group) group.push(sector)
    else groups.set(id, [sector])
  }
  return [...groups].map(([id, sectors]) => ({
    id, name: id === null ? 'Sem prédio definido' : buildings.get(id) ?? 'Prédio indisponível', sectors,
  })).sort((first, second) => first.id === null ? 1 : second.id === null ? -1 : first.name.localeCompare(second.name, 'pt-BR'))
})
const removalDialog = ref<HTMLDialogElement>()
type RemovableSector = Reference & { predio_id?: number | null }
const selectedSector = ref<RemovableSector>()
const currentSector = computed(() => references.value?.setor_id.find(item => String(item.id) === route.params.setor))
const canRemoveSector = computed(() => session.user?.perfil === 'TITULAR')
const removalBuilding = computed(() => references.value?.predio_id.find(item => item.id === selectedSector.value?.predio_id)?.nome)
const removalPassword = ref('')
const removalError = ref('')
const removing = ref(false)
const removalNotice = ref('')

async function confirmRemoval(sector: SectorSummary | RemovableSector) {
  if (!canRemoveSector.value || sector.id === null) return
  selectedSector.value = { ...sector, id: sector.id }
  removalPassword.value = ''
  removalError.value = ''
  removalNotice.value = ''
  await nextTick()
  removalDialog.value?.showModal()
  removalDialog.value?.querySelector<HTMLInputElement>('#remove-sector-password')?.focus()
}

function closeRemoval() {
  if (removing.value) return
  removalDialog.value?.close()
  removalPassword.value = ''
  selectedSector.value = undefined
}

async function removeSector() {
  const sector = selectedSector.value
  if (!sector?.id || removing.value) return
  removing.value = true
  removalError.value = ''
  try {
    await api('/setores/' + sector.id, { method: 'DELETE', body: JSON.stringify({ senha: removalPassword.value }) })
  } catch (issue) {
    removalError.value = (issue as Error).message
    return
  } finally {
    removing.value = false
    removalPassword.value = ''
  }
  closeRemoval()
  removalNotice.value = 'Setor excluído.'
  references.value = null
  if (filters.value.setor_id === String(sector.id)) filters.value.setor_id = ''
  if (inSector.value) {
    await router.replace({ name: 'assets', query: { ...applied.value, setor_id: filters.value.setor_id || undefined } })
    return
  }
  await load(1, true)
}
const result = ref<{ total: number; itens: Asset[] }>({ total: 0, itens: [] })
const pages = computed(() => Math.max(1, Math.ceil(result.value.total / 20)))
const error = ref('')
const loading = ref(true)
const sectorName = computed(() => route.params.setor === 'sem-setor' ? 'Sem setor informado'
  : references.value?.setor_id.find(item => String(item.id) === route.params.setor)?.nome ?? 'Setor')
const categoryNames = computed(() => new Map(references.value?.categoria_id.map(item => [item.id, item.nome])))
const categoryBlocks = computed(() => {
  const groups = new Map<number | null, Asset[]>()
  for (const asset of result.value.itens) {
    const group = groups.get(asset.categoria_id)
    if (group) group.push(asset)
    else groups.set(asset.categoria_id, [asset])
  }
  return [...groups].map(([id, items]) => ({
    id, name: id === null ? 'Sem categoria' : categoryNames.value.get(id) ?? 'Categoria indisponível', items,
  }))
})
let request = 0
async function load(next = 1, apply = false) {
  const current = ++request
  const detail = inSector.value
  const sector = String(route.params.setor ?? '')
  const sort = appliedOrder
  const sortDirection = appliedDirection
  loading.value = true
  error.value = ''
  try {
    references.value ??= await api<References>('/referencias')
    if (current !== request) return
    if (apply) applied.value = { ...filters.value, q: search.value }
    const args = { ...applied.value }
    if (detail) {
      if (sector !== 'sem-setor' && !references.value.setor_id.some(item => String(item.id) === sector)) {
        error.value = 'Setor não encontrado.'
        return
      }
      const data = await api<{ total: number; itens: Asset[] }>('/bens?' + query({
        ...args, setor_id: sector === 'sem-setor' ? '' : sector,
        sem_setor: String(sector === 'sem-setor'), agrupar_categoria: 'true',
        ordem: sort, direcao: sortDirection, pagina: next,
      }))
      if (current === request) { result.value = data; page.value = next }
    } else {
      const data = await api<SectorSummary[]>('/setores/resumo?' + query(args))
      if (current === request) sectors.value = data
    }
  } catch (issue) {
    if (current === request) error.value = (issue as Error).message
  } finally {
    if (current === request) loading.value = false
  }
}

async function reloadLocations() {
  locationError.value = ''
  try { references.value = await api<References>('/referencias') }
  catch (issue) { locationError.value = (issue as Error).message }
}

async function sectorCreated(sector: Reference) {
  if (references.value) {
    references.value.setor_id = [...references.value.setor_id, sector]
      .sort((left, right) => left.nome.localeCompare(right.nome, 'pt-BR'))
  }
  for (const key of Object.keys(filters.value) as (keyof typeof filters.value)[]) filters.value[key] = ''
  search.value = ''
  await searchAssets()
}

watch(() => route.fullPath, () => {
  newSector.value = false
  showLocations.value = false
  if (!['assets', 'sector-assets'].includes(String(route.name))) return
  for (const key of Object.keys(filters.value) as (keyof typeof filters.value)[]) {
    const value = route.query[key]
    filters.value[key] = typeof value === 'string' ? value : ''
  }
  const sort = route.query.ordem
  order.value = typeof sort === 'string' && ['nome', 'numero_patrimonio', 'criado_em', 'valor_aquisicao'].includes(sort) ? sort : 'nome'
  direction.value = route.query.direcao === 'desc' ? 'desc' : 'asc'
  appliedOrder = order.value
  appliedDirection = direction.value
  search.value = typeof route.query.q === 'string' ? route.query.q : ''
  void load(1, true)
}, { immediate: true })
</script>

<template>
  <RouterLink v-if="inSector" class="back-link" :to="{ name: 'assets', query: applied }"><ArrowLeft :size="16" /> Todos os setores</RouterLink>
  <div class="page-heading">
    <div><h1>{{ inSector ? sectorName : 'Patrimônios' }}</h1><p>{{ inSector ? 'Bens deste setor, agrupados por categoria.' : 'Abra um setor para ver os bens por categoria.' }}</p></div>
    <div v-if="inSector && currentSector" class="heading-actions">
      <button v-if="canRemoveSector" type="button" class="button danger sector-delete" aria-haspopup="dialog"
        :aria-label="'Excluir setor ' + currentSector.nome" title="Excluir setor"
        @click="confirmRemoval(currentSector)"><Trash2 :size="17" aria-hidden="true" /></button>
      <RouterLink class="button primary" :to="{ name: 'create', query: { setor: String(currentSector.id) } }"><Plus :size="18" /> Cadastrar bem</RouterLink>
    </div>
    <div v-else-if="!inSector" class="heading-actions">
      <button v-if="references" class="button secondary" type="button" :aria-expanded="showLocations"
        :aria-controls="showLocations ? 'inventory-locations' : undefined" @click="showLocations = !showLocations">
        <Building2 :size="18" aria-hidden="true" /> Prédios e salas
      </button>
      <button v-if="session.user?.perfil === 'TITULAR'" class="button primary" type="button"
        :aria-expanded="newSector" :aria-controls="newSector ? 'new-sector-form' : undefined" @click="newSector = !newSector">
        <Plus :size="18" /> {{ newSector ? 'Fechar cadastro de setor' : 'Novo setor' }}
      </button>
    </div>
  </div>
  <div v-if="!inSector && newSector" id="new-sector-form"><ReferenceForm kind="setor" :buildings="references?.predio_id" @created="sectorCreated" /></div>
  <template v-if="!inSector && references">
    <section v-if="showLocations" id="inventory-locations" class="panel stack inventory-locations">
      <h2>Prédios e salas</h2>
      <p v-if="locationError" class="error" role="alert">{{ locationError }}</p>
      <template v-if="session.user?.perfil === 'TITULAR'">
        <ReferenceForm kind="prédio" @created="reloadLocations" />
        <ReferenceForm v-if="references.predio_id.length" kind="sala"
          :buildings="references.predio_id" @created="reloadLocations" />
      </template>
      <p v-if="!references.predio_id.length">Nenhum prédio cadastrado.</p>
      <ul v-else>
        <li v-for="building in references.predio_id" :key="building.id">
          <strong>{{ building.nome }}</strong>
          <ul v-if="references.sala_id.some(room => room.predio_id === building.id)">
            <li v-for="room in references.sala_id.filter(room => room.predio_id === building.id)" :key="room.id">{{ room.nome }}</li>
          </ul>
          <span v-else> · Sem salas cadastradas</span>
        </li>
      </ul>
    </section>
  </template>
  <form class="panel filter-panel asset-search-panel" @submit.prevent="searchAssets">
    <div class="asset-query" :class="{ 'asset-query-sort': inSector }">
      <label>Pesquisa<input v-model="search" maxlength="160" placeholder="Nome, patrimônio ou série"></label>
      <label v-if="inSector">Ordenar por<select v-model="order"><option value="nome">Nome</option><option value="numero_patrimonio">Número patrimonial</option><option value="criado_em">Data de cadastro</option><option value="valor_aquisicao">Valor de aquisição</option></select></label>
      <label v-if="inSector">Direção<select v-model="direction"><option value="asc">Crescente</option><option value="desc">Decrescente</option></select></label>
    </div>
    <div class="asset-filter-controls">
      <AssetFilters v-model="filters" :references="references" :hide-sector="inSector" class="asset-filters" />
      <div class="heading-actions asset-filter-actions">
        <button v-if="hasFilters" type="button" class="button secondary" :disabled="loading" @click="clearFilters">Limpar filtros</button>
        <button class="button primary" :disabled="loading"><Search :size="17" aria-hidden="true" /> Pesquisar</button>
      </div>
    </div>
  </form>
  <p v-if="removalNotice" class="notice" data-signal="success" role="status">{{ removalNotice }}</p>
  <dialog ref="removalDialog" class="panel modal-panel sector-removal" aria-labelledby="remove-sector-title" @cancel.prevent="closeRemoval">
    <form v-if="selectedSector" class="stack" @submit.prevent="removeSector">
      <h2 id="remove-sector-title">Excluir {{ selectedSector.nome }}?</h2>
      <p v-if="removalBuilding">{{ removalBuilding }}</p>
      <p>Tem certeza de que deseja excluir este setor? Confirme com sua senha atual.</p>
      <PasswordField id="remove-sector-password" v-model="removalPassword" label="Senha atual"
        autocomplete="current-password" maxlength="256" required />
      <p v-if="removalError" class="error" role="alert">{{ removalError }}</p>
      <div class="actions">
        <button type="button" class="button secondary" :disabled="removing" @click="closeRemoval">Cancelar</button>
        <button type="submit" class="button danger" :disabled="removing">{{ removing ? 'Excluindo…' : 'Confirmar exclusão' }}</button>
      </div>
    </form>
  </dialog>
  <p v-if="loading" class="panel empty" role="status">Carregando patrimônios…</p>
  <p v-else-if="error" class="error" role="alert">{{ error }}</p>
  <template v-else-if="!inSector">
    <div v-if="sectorGroups.length" class="sector-building-groups">
      <section v-for="group in sectorGroups" :key="group.id ?? 'sem-predio'" class="stack">
        <h2>{{ group.name }}</h2>
        <div class="sector-cards">
          <article v-for="sector in group.sectors" :key="sector.id ?? 'sem-setor'" class="panel sector-card"
            :class="{ 'sector-card-removable': canRemoveSector && sector.id !== null }">
            <RouterLink class="sector-card-link"
              :to="{ name: 'sector-assets', params: { setor: sector.id ?? 'sem-setor' }, query: { ...applied, setor_id: undefined } }">
              <span class="metric-icon"><Building2 :size="20" aria-hidden="true" /></span>
              <span><strong>{{ sector.nome }}</strong><small>{{ number.format(sector.total) }} {{ sector.total === 1 ? 'bem' : 'bens' }}</small></span>
              <ArrowRight :size="18" aria-hidden="true" />
            </RouterLink>
            <div v-if="sector.id !== null" class="heading-actions">
              <RouterLink class="button secondary sector-card-action"
                :to="{ name: 'create', query: { setor: String(sector.id) } }" :aria-label="'Cadastrar bem em ' + sector.nome">
                <Plus :size="16" aria-hidden="true" /> Cadastrar bem
              </RouterLink>
            </div>
            <button v-if="canRemoveSector && sector.id !== null" type="button" class="button danger sector-delete sector-delete-corner"
              aria-haspopup="dialog" :aria-label="'Excluir setor ' + sector.nome" title="Excluir setor" @click="confirmRemoval(sector)">
              <Trash2 :size="14" aria-hidden="true" />
            </button>
          </article>
        </div>
      </section>
    </div>
    <p v-else class="panel empty" role="status">Nenhum patrimônio encontrado.</p>
  </template>
  <section v-else class="panel">
    <p v-if="!result.itens.length" class="empty" role="status">Nenhum patrimônio encontrado neste setor.</p>
    <template v-else>
      <div class="sector-blocks">
        <section v-for="block in categoryBlocks" :key="block.id ?? 'sem-categoria'" class="sector-block">
          <h2>{{ block.name }}</h2>
          <div class="table-wrap" tabindex="0" role="region" :aria-label="'Bens · ' + block.name"><table>
            <thead><tr><th scope="col">Patrimônio</th><th scope="col">Nome</th><th scope="col">Conservação</th><th scope="col">Valor de aquisição</th><th v-if="block.id === null" scope="col">Categoria</th></tr></thead>
            <tbody><tr v-for="asset in block.items" :key="asset.id">
              <td>{{ asset.numero_patrimonio }}</td><td><RouterLink :to="{ name: 'detail', params: { id: asset.id }, query: listQuery }">{{ asset.nome }}</RouterLink></td>
              <td>{{ asset.estado_conservacao ?? 'Não informado' }}</td><td>{{ money(asset.valor_aquisicao) }}</td>
              <td v-if="block.id === null"><RouterLink :to="{ name: 'edit', params: { id: asset.id }, query: listQuery }" :aria-label="'Categorizar ' + asset.nome">Categorizar bem</RouterLink></td>
            </tr></tbody>
          </table></div>
        </section>
      </div>
      <div class="pagination"><span>{{ number.format(result.total) }} registros · Página {{ page }} de {{ pages }}</span><button class="icon-button" :disabled="page === 1" aria-label="Página anterior" @click="load(page - 1)"><ArrowLeft :size="18" /></button><button class="icon-button" :disabled="page >= pages" aria-label="Próxima página" @click="load(page + 1)"><ArrowRight :size="18" /></button></div>
    </template>
  </section>
</template>

<style scoped>
.asset-search-panel { display: grid; }
.asset-query, .asset-filter-controls, .asset-filters {
  gap: 12px;
  align-items: end;
}
.asset-query, .asset-filters { display: grid; }
.asset-query-sort { grid-template-columns: minmax(0, 2fr) repeat(2, minmax(0, 1fr)); }
.asset-filter-controls { display: flex; flex-wrap: wrap; }
.asset-filters {
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 10rem), 1fr));
  flex: 1 1 30rem;
}
.asset-filter-actions { margin-inline-start: auto; }

@media (max-width: 640px) {
  .asset-query-sort { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .asset-query-sort > :first-child { grid-column: 1 / -1; }
}
@media (max-width: 360px) {
  .asset-query-sort { grid-template-columns: minmax(0, 1fr); }
}
.sector-delete { inline-size: 44px; min-block-size: 44px; padding: 0; flex: 0 0 auto; }
.sector-card-removable .heading-actions { padding-inline-end: 34px; }
.sector-delete-corner {
  position: absolute;
  inset-block-end: 8px;
  inset-inline-end: 8px;
  z-index: 1;
  inline-size: 30px;
  min-block-size: 30px;
}
</style>
