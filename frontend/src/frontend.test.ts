import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { makeRouter } from './router'
import { useTheme } from './stores/theme'
import Login from './pages/Login.vue'
import AccountAccess from './pages/AccountAccess.vue'
import Dashboard from './pages/Dashboard.vue'
import Overview from './pages/Overview.vue'
import AssetPage from './pages/AssetPage.vue'
import Assets from './pages/Assets.vue'
import ReferenceForm from './components/ReferenceForm.vue'
import History from './pages/History.vue'
import Audit from './pages/Audit.vue'
import AssetImport from './components/AssetImport.vue'
import Spreadsheets from './pages/Spreadsheets.vue'
import Stock from './pages/Stock.vue'
import UserRegistration from './pages/UserRegistration.vue'
import Intelligence from './pages/Intelligence.vue'
import ChartPanel from './components/ChartPanel.vue'
import ExperienceHeader from './components/ExperienceHeader.vue'
import { useConquests } from './stores/conquests'
import { api, ApiError } from './services/api'
import type { Point } from './types'

const references = {
  categoria_id: [], predio_id: [], setor_id: [{ id: 4, nome: 'Laboratório' }],
  sala_id: [], estados: [], setores_escrita: [4],
}
const user = { id: 1, nome: 'Usuário fictício', perfil: 'ESTAGIARIO', demonstracao: true }
const data = { total: 0, valor_aquisicao: null, sem_valor: 0, categorias: 0, setores: 0,
  distribuicoes: { categorias: [], setores: [], predios: [], conservacao: [] }, evolucao: [] }
const fetchMock = vi.fn()
const answer = (data: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
}))

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('scrollTo', vi.fn())
  localStorage.clear()
})

async function setup(path = '/') {
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = makeRouter(createMemoryHistory())
  await router.push(path)
  return { router, global: { plugins: [pinia, router] } }
}

describe('Interface SIGA', () => {
  it('apresenta um erro legível quando o servidor responde com HTML em vez de JSON', async () => {
    fetchMock.mockResolvedValueOnce(new Response('<!doctype html><title>Proxy</title>', {
      headers: { 'Content-Type': 'text/html' },
    }))
    await expect(api('/dashboard')).rejects.toEqual(
      new ApiError(200, 'O serviço retornou uma resposta inválida. Tente novamente.'),
    )
  })

  it('protege rotas e envia as credenciais pelo serviço de login', async () => {
    fetchMock.mockResolvedValueOnce(await answer({ detail: 'Entre novamente.' }, 401))
    const { router, global } = await setup('/patrimonios')
    expect(router.currentRoute.value.path).toBe('/entrar')
    const wrapper = mount(Login, { global })
    await wrapper.get('input[autocomplete=username]').setValue('estagiario.demo@siga.example')
    const password = wrapper.get('#login-password')
    await password.setValue('senha-ficticia')
    await wrapper.get('button[aria-label="Mostrar senha"]').trigger('click')
    expect(password.attributes('type')).toBe('text')
    expect((password.element as HTMLInputElement).value).toBe('senha-ficticia')
    await wrapper.get('button[aria-label="Ocultar senha"]').trigger('click')
    expect(password.attributes('type')).toBe('password')
    fetchMock.mockResolvedValueOnce(await answer(user))
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(fetchMock.mock.calls[1][0]).toBe('/api/auth/login')
    expect(router.currentRoute.value.path).toBe('/')
    wrapper.unmount()
  })

  it('apresenta erro de autenticação ao usuário', async () => {
    const { global } = await setup('/entrar')
    fetchMock.mockResolvedValueOnce(await answer({ detail: 'E-mail ou senha inválidos.' }, 401))
    const wrapper = mount(Login, { global })
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toContain('E-mail ou senha inválidos')
    wrapper.unmount()
  })

  it('persiste a alternância de tema', () => {
    setActivePinia(createPinia())
    const theme = useTheme()
    theme.toggle()
    expect(document.documentElement.dataset.theme).toBe('dark')
    setActivePinia(createPinia())
    expect(useTheme().dark).toBe(true)
  })

  it('segue o tema do sistema quando ainda não há preferência local', () => {
    const media = { matches: true, onchange: null as ((event: MediaQueryListEvent) => void) | null }
    vi.stubGlobal('matchMedia', () => media)
    try {
      const theme = useTheme(createPinia())
      theme.restoreLocal()
      expect(document.documentElement.dataset.theme).toBe('dark')
      media.onchange?.({ matches: false } as MediaQueryListEvent)
      expect(document.documentElement.dataset.theme).toBe('light')
      theme.toggle()
      expect(media.onchange).toBeNull()
      expect(localStorage.getItem('siga-theme')).toBe('dark')
    } finally {
      vi.stubGlobal('matchMedia', undefined)
    }
  })

  it('renderiza os indicadores vazios e apresenta falha da API', async () => {
    fetchMock.mockImplementation((url: string) => url.endsWith('/me') ? answer(user)
      : url.endsWith('/referencias') ? answer(references) : answer(data))
    const { global } = await setup()
    const wrapper = mount(Dashboard, { global: { ...global, stubs: { ChartPanel: true } } })
    await flushPromises()
    expect(wrapper.text()).toContain('Relatórios e indicadores')
    expect(wrapper.text()).toContain('Não informado')
    fetchMock.mockResolvedValueOnce(await answer({ detail: 'Falha ao buscar indicadores.' }, 503))
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toContain('Falha ao buscar indicadores')
    wrapper.unmount()
  })

  it('mostra bens recentes e atalhos na visão geral', async () => {
    fetchMock.mockImplementation((url: string) => url.endsWith('/me') ? answer(user)
      : url.endsWith('/dashboard') ? answer({ ...data, total: 1, valor_aquisicao: '125.50', categorias: 2, setores: 3 })
      : url.endsWith('/duplicidades/indicadores') ? answer({ pendentes: 1, alta: 1, revisadas: 0, corrigidas: 0, confirmadas: 0, bens: 2, periodo_dias: 90, criterios: [], identificacoes: {}, correcoes: {} })
      : answer({
      total: 1, itens: [{ id: 31, nome: 'Computador', numero_patrimonio: '00005', criado_em: '2026-12-06T12:00:00Z' }],
    }))
    const { global } = await setup('/')
    const wrapper = mount(Overview, { global })
    await flushPromises()
    expect(wrapper.get('h1').text()).toBe('Visão geral')
    expect(wrapper.get('a[href="/patrimonios/31"]').text()).toContain('Computador')
    expect(wrapper.get('a[href="/planilhas"]').text()).toContain('Planilhas')
    expect(wrapper.get('a[href="/analise"]').text()).toContain('Análise inteligente')
    expect(wrapper.get('a[href="/patrimonios/duplicidades"]').text()).toContain('Revisar suspeitas')
    const cards = wrapper.findAll('.metric').slice(0, 4)
    expect(cards.map(card => card.get('h2').text())).toEqual(['Total de patrimônios', 'Valor de aquisição', 'Categorias', 'Setores'])
    expect(cards.map(card => card.get('strong').text())).toEqual(['1', 'R$ 125,50', '2', '3'])
    expect(wrapper.find('form').exists()).toBe(false)
    wrapper.unmount()
  })

  it('envia os campos do formulário preservando zeros e valor decimal', async () => {
    fetchMock.mockImplementation((url: string) => url.endsWith('/me') ? answer(user)
      : url.endsWith('/referencias') ? answer(references) : answer({ id: 31, numero_patrimonio: '00005' }))
    const { global, router } = await setup('/patrimonios/novo')
    const wrapper = mount(AssetPage, { global })
    await flushPromises()
    const inputs = wrapper.findAll('input')
    await inputs[0].setValue('00005')
    await inputs[1].setValue('Computador')
    await wrapper.findAll('select')[2].setValue('4')
    await wrapper.get('[inputmode=decimal]').setValue('15,90')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    const request = fetchMock.mock.calls.find(([url, options]) => url === '/api/bens' && options.method === 'POST')
    expect(JSON.parse(request?.[1].body)).toMatchObject({
      numero_patrimonio: '00005', nome: 'Computador', valor_aquisicao: '15.90', setor_id: 4,
    })
    expect(router.currentRoute.value.path).toBe('/patrimonios/31')
    wrapper.unmount()
  })
})

describe('Histórico e auditoria', () => {
  it('mostra autoria, ação e data e oculta exportação sem autorização', async () => {
    fetchMock.mockImplementation((url: string) => url.endsWith('/me') ? answer(user) : answer({
      total: 1, exportacao_disponivel: false,
      itens: [{ id: 1, bem_id: 2, autor: 'Autor de teste', acao: 'Cadastro patrimonial',
        numero_patrimonio: '001', campos: ['nome'], ocorrido_em: '2026-12-06T12:00:00-03:00' }],
    }))
    const { global } = await setup('/historico')
    const wrapper = mount(History, { global })
    await flushPromises()
    expect(wrapper.get('table').text()).toContain('Autor de teste')
    expect(wrapper.get('table').text()).toContain('Cadastro patrimonial')
    expect(wrapper.text()).not.toContain('Baixar planilha')
    wrapper.unmount()
  })

  it('atualiza o histórico ao navegar entre a ficha e a consulta geral', async () => {
    fetchMock.mockImplementation((url: string) => {
      if (url.endsWith('/me')) return answer(user)
      const filtered = url.includes('bem_id=2')
      return answer({ total: 1, exportacao_disponivel: false, itens: [{
        id: 1, bem_id: 2, autor: filtered ? 'Autor da ficha' : 'Autor da consulta geral',
        acao: 'Cadastro patrimonial', numero_patrimonio: '001', campos: [], ocorrido_em: '2026-12-06T12:00:00-03:00',
      }] })
    })
    const { global, router } = await setup('/historico?bem=2')
    const wrapper = mount(History, { global })
    await flushPromises()
    expect(wrapper.get('table').text()).toContain('Autor da ficha')
    await router.push('/historico')
    await flushPromises()
    expect(wrapper.get('table').text()).toContain('Autor da consulta geral')
    wrapper.unmount()
  })

  it('bloqueia a rota de auditoria para o estagiário', async () => {
    fetchMock.mockImplementation(() => answer(user))
    const { router } = await setup('/auditoria')
    expect(router.currentRoute.value.path).toBe('/')
  })

  it('oferece abertura ao titular e carrega sessões', async () => {
    fetchMock.mockImplementation((url: string) => url.endsWith('/me') ? answer({ ...user, perfil: 'TITULAR' })
      : answer({ total: 1, itens: [{ id: 1, titulo: 'Conferência de teste', status: 'ABERTA', titular_id: user.id }] }))
    const { global } = await setup('/auditoria')
    const wrapper = mount(Audit, { global })
    await flushPromises()
    expect(wrapper.text()).toContain('Abrir sessão')
    expect(wrapper.text()).toContain('Conferência de teste')
    wrapper.unmount()
  })

  it('permite recuperar uma sessão já criada sem repetir o cadastro', async () => {
    let detailCalls = 0
    fetchMock.mockImplementation((url: string, options: RequestInit) => {
      if (url.endsWith('/me')) return answer({ ...user, perfil: 'TITULAR' })
      if (url.endsWith('/referencias')) return answer(references)
      if (url.startsWith('/api/bens?')) return answer({
        total: 1, itens: [{ id: 1, nome: 'Microscópio', numero_patrimonio: '001' }],
      })
      if (url === '/api/auditorias/12') {
        if (++detailCalls === 1) return answer({ detail: 'Falha ao carregar a sessão.' }, 503)
        return answer({ id: 12, titulo: 'Inventário', titular_id: 1, status: 'ABERTA', itens: [], inspecao: null })
      }
      if (options?.method === 'POST') return answer({ id: 12, titulo: 'Inventário', titular_id: 1, status: 'ABERTA' }, 201)
      return answer({ total: 0, itens: [] })
    })
    const { global } = await setup('/auditoria')
    const wrapper = mount(Audit, { global })
    await flushPromises()
    await wrapper.get('.page-heading button').trigger('click')
    await flushPromises()
    await wrapper.get('input[type=checkbox]').setValue(true)
    const form = wrapper.findAll('form')[1]
    await form.get('input').setValue('Inventário')
    await form.trigger('submit')
    await flushPromises()
    expect(wrapper.find('.audit-setup').exists()).toBe(false)
    expect(wrapper.get('[role=alert]').text()).toContain('Falha ao carregar')
    await wrapper.get('[data-action=retry-audit]').trigger('click')
    await flushPromises()
    expect(wrapper.get('.status-heading').text()).toContain('Inventário')
    expect(wrapper.get('.status-heading .status-chip[data-signal="info"]').text()).toBe('Aberta')
    expect(fetchMock.mock.calls.filter(([, options]) => options?.method === 'POST')).toHaveLength(1)
    wrapper.unmount()
  })

  it('combina prédio e setor e preserva bens selecionados ao paginar', async () => {
    fetchMock.mockImplementation((url: string) => {
      if (url.endsWith('/me')) return answer({ ...user, perfil: 'TITULAR' })
      if (url.endsWith('/referencias')) return answer({ ...references, predio_id: [{ id: 2, nome: 'Bloco A' }] })
      if (!url.startsWith('/api/bens?')) return answer({ itens: [], total: 0 })
      const params = new URLSearchParams(url.split('?')[1])
      if (params.get('pagina') === '2') return answer({ itens: [{ id: 2, nome: 'Cadeira', numero_patrimonio: '002' }], total: 31 })
      return answer({ itens: [{ id: 1, nome: 'Microscópio', numero_patrimonio: '001' }], total: 31 })
    })
    const { global } = await setup('/auditoria')
    const wrapper = mount(Audit, { global })
    await flushPromises()
    await wrapper.get('.page-heading button').trigger('click')
    await flushPromises()
    const [building, sector] = wrapper.findAll('select')
    await building.setValue('2')
    await sector.setValue('4')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(fetchMock.mock.calls.at(-1)?.[0]).toContain('predio_id=2&setor_id=4&pagina=1')
    await wrapper.get('input[type=checkbox]').setValue(true)
    await wrapper.get('.audit-setup .pagination button:last-child').trigger('click')
    await flushPromises()
    expect(fetchMock.mock.calls.at(-1)?.[0]).toContain('predio_id=2&setor_id=4&pagina=2')
    expect(wrapper.get('.audit-asset-list').text()).toContain('Cadeira')
    expect(wrapper.findAll('form')[1].text()).toContain('Microscópio')
    wrapper.unmount()
  })

})

it('libera a seleção do arquivo somente com categoria, prédio e setor', async () => {
  const wrapper = mount(AssetImport, { props: { references: {
    ...references, categoria_id: [{ id: 1, nome: 'Informática' }], predio_id: [{ id: 2, nome: 'Bloco A' }],
  } } })
  const selects = wrapper.findAll('select')
  const upload = wrapper.get('input[type=file]')
  expect(upload.attributes('disabled')).toBeDefined()
  await selects[0].setValue('1')
  await selects[1].setValue('2')
  expect(upload.attributes('disabled')).toBeDefined()
  await selects[2].setValue('4')
  expect(upload.attributes('disabled')).toBeUndefined()
  await selects[1].setValue('')
  expect(upload.attributes('disabled')).toBeDefined()
  wrapper.unmount()
})

it('alterna a série mensal e oferece exportações na tela de relatórios', async () => {
  fetchMock.mockImplementation((url: string) => url.endsWith('/me') ? answer(user)
    : url.endsWith('/referencias') ? answer(references) : answer({
      ...data, total: 7, descartados: 1,
      distribuicoes: { ...data.distribuicoes, conservacao: [
        { nome: 'Ruim', total: 2 }, { nome: 'BOM', total: 2 }, { nome: 'Regular', total: 2 },
        { nome: 'Não informado', total: 1, ausente: true },
      ] },
      atividade: [{ mes: '2026-12', cadastros: 7, edicoes: 2, planilhas: 1, bens_importados: 4, conferencias: 3 }],
    }))
  const { global } = await setup('/relatorios')
  const wrapper = mount(Dashboard, { global: { ...global, stubs: { ChartPanel: true } } })
  await flushPromises()
  expect(wrapper.get('h1').text()).toBe('Relatórios e indicadores')
  expect(wrapper.find('a[href*="/patrimonio/pdf"]').exists()).toBe(true)
  const conservation = wrapper.findAllComponents(ChartPanel).find(chart => chart.props('title') === 'Estado de conservação')
  const conservationPoints = conservation?.props('points') as Point[] | undefined
  expect(conservationPoints?.map(point => point.cor)).toEqual([
    'conservacao-bom', 'conservacao-regular', 'conservacao-ruim', 'conservacao-ausente',
  ])
  const activity = wrapper.findAllComponents(ChartPanel).find(chart => String(chart.props('title')).startsWith('Atividade'))
  expect(activity?.props('points')).toEqual([{ nome: '2026-12', total: 7 }])
  const planilhas = wrapper.findAll('button').find(button => button.text() === 'Planilhas confirmadas')
  await planilhas?.trigger('click')
  expect(planilhas?.attributes('aria-pressed')).toBe('true')
  expect(activity?.props('points')).toEqual([{ nome: '2026-12', total: 1 }])
  wrapper.unmount()
})

it('exibe somente cards de setor e agrupa categorias ao abrir o card', async () => {
  fetchMock.mockImplementation((url: string) => {
    if (url.endsWith('/me')) return answer(user)
    if (url.endsWith('/referencias')) return answer({ ...references, categoria_id: [{ id: 3, nome: 'Equipamentos' }] })
    if (url.includes('/setores/resumo')) return answer([{ id: 4, nome: 'Laboratório', total: 2 }])
    return answer({ total: 2, itens: [
      { id: 1, setor_id: 4, categoria_id: 3, nome: 'Microscópio', numero_patrimonio: '0001', valor_aquisicao: null },
      { id: 2, setor_id: 4, categoria_id: null, nome: 'Mesa', numero_patrimonio: '0002', valor_aquisicao: null },
    ] })
  })
  const { global, router } = await setup('/patrimonios')
  const wrapper = mount(Assets, { global })
  await flushPromises()
  expect(wrapper.findAll('.sector-card')).toHaveLength(1)
  expect(wrapper.find('table').exists()).toBe(false)
  expect(wrapper.get('.sector-card-link').attributes('href')).toContain('/patrimonios/setor/4')
  await router.push('/patrimonios/setor/4')
  await flushPromises()
  const blocks = wrapper.findAll('.sector-block')
  expect(blocks[0].text()).toContain('Equipamentos')
  expect(blocks[0].text()).toContain('Microscópio')
  expect(blocks[1].text()).toContain('Sem categoria')
  expect(blocks[1].get('a[aria-label="Categorizar Mesa"]').attributes('href')).toBe('/patrimonios/2/editar')
  wrapper.unmount()
})

it('cadastra um setor na lista, mostra seu card vazio e abre a ficha com o setor selecionado', async () => {
  const sector = { id: 12, nome: 'Biblioteca', predio_id: 2 }
  let registered = false
  fetchMock.mockImplementation((url: string) => {
    if (url.endsWith('/me')) return answer({ ...user, perfil: 'TITULAR' })
    if (url.endsWith('/setores')) { registered = true; return answer(sector, 201) }
    if (url.endsWith('/referencias')) return answer({ ...references,
      predio_id: [{ id: 2, nome: 'Bloco A' }],
      setor_id: registered ? [...references.setor_id, sector] : references.setor_id,
      setores_escrita: registered ? [4, 12] : [4],
    })
    return answer(registered ? [{ ...sector, total: 0 }] : [])
  })
  const { global, router } = await setup('/patrimonios')
  const wrapper = mount(Assets, { global })
  await flushPromises()
  const trigger = wrapper.findAll('button').find(button => button.text() === 'Novo setor')
  expect(trigger).toBeDefined()
  await trigger?.trigger('click')
  const sectorForm = wrapper.findComponent(ReferenceForm)
  await sectorForm.get('input').setValue('Biblioteca')
  await sectorForm.get('select').setValue(2)
  await sectorForm.get('form').trigger('submit')
  await flushPromises()
  expect(sectorForm.text()).toContain('Setor cadastrado')
  expect(wrapper.get('.sector-card').text()).toContain('0 bens')
  expect(wrapper.get('.sector-building-groups h2').text()).toBe('Bloco A')
  const link = wrapper.get('a[aria-label="Cadastrar bem em Biblioteca"]')
  expect(link.attributes('href')).toBe('/patrimonios/novo?setor=12')
  wrapper.unmount()
  await router.push('/patrimonios/novo?setor=12')
  const page = mount(AssetPage, { global })
  await flushPromises()
  const selects = page.findAll('select')
  expect(selects.filter(select => select.element.value === '12')).toHaveLength(1)
  await router.push({ name: 'create', query: { setor: '12', modo: 'planilha' } })
  await flushPromises()
  expect(page.findAll('select').filter(select => select.element.value === '12')).toHaveLength(1)
  expect(page.find('input[type=file]').exists()).toBe(true)
  page.unmount()
})

it('seleciona na ficha a categoria criada pelo titular para um bem sem categoria', async () => {
  fetchMock.mockImplementation((url: string) =>
    url.endsWith('/me') ? answer({ ...user, perfil: 'TITULAR' })
      : url.endsWith('/referencias') ? answer(references)
      : url.endsWith('/categorias') ? answer({ id: 14, nome: 'Audiovisual' }, 201)
      : answer({ id: 2, setor_id: 4, categoria_id: null, numero_patrimonio: '00002', nome: 'Projetor' }))
  const { global } = await setup('/patrimonios/2/editar')
  const wrapper = mount(AssetPage, { global })
  await flushPromises()
  const categoryForm = wrapper.findComponent(ReferenceForm)
  expect(categoryForm.props('kind')).toBe('categoria')
  await categoryForm.get('input').setValue('Audiovisual')
  await categoryForm.get('form').trigger('submit')
  await flushPromises()
  expect(categoryForm.text()).toContain('Categoria criada e selecionada')
  const categorySelect = wrapper.findAll('select').find(select => select.find('option[value="14"]').exists())
  expect(categorySelect?.element.value).toBe('14')
  wrapper.unmount()
})

it('envia uma planilha com identificação do processo e oferece download', async () => {
  let uploaded = false
  fetchMock.mockImplementation((url: string, options?: RequestInit) => {
    if (url.endsWith('/me')) return answer(user)
    if (options?.method === 'POST') { uploaded = true; return answer({ id: 7 }, 201) }
    return answer({ total: Number(uploaded), itens: uploaded ? [
      { id: 7, processo: 'Preparação de laboratório', arquivo: 'equipamentos.xlsx',
        autor: 'Equipe de teste', enviada_em: '2026-12-06T11:00:00-03:00', tamanho: 1234 },
    ] : [] })
  })
  const { global } = await setup('/planilhas')
  const wrapper = mount(Spreadsheets, { global })
  await flushPromises()
  await wrapper.get('form input[maxlength="160"]').setValue('Preparação de laboratório')
  const upload = wrapper.get('input[type=file]')
  Object.defineProperty(upload.element, 'files', { value: [new File(['amostra'], 'equipamentos.xlsx')] })
  await upload.trigger('change')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.text()).toContain('Planilha enviada.')
  expect(wrapper.get('a[aria-label="Baixar equipamentos.xlsx"]').attributes('href')).toBe('/api/planilhas/7/arquivo')
  wrapper.unmount()
})

it('bloqueia a tela de cadastro de usuários para o estagiário', async () => {
  fetchMock.mockImplementation(() => answer(user))
  const { router } = await setup('/usuarios/novo')
  expect(router.currentRoute.value.path).toBe('/')
})

it('valida confirmação da senha e cadastra uma conta de titular', async () => {
  fetchMock.mockImplementation((url: string) => url.endsWith('/me') ? answer({ ...user, perfil: 'TITULAR' })
    : answer({ id: 9, nome: 'Pessoa de teste', email: 'pessoa.teste@siga.example', perfil: 'TITULAR' }, 201))
  const { global } = await setup('/usuarios/novo')
  const wrapper = mount(UserRegistration, { global })
  const [name, email] = wrapper.findAll('input')
  await name.setValue('Pessoa de teste')
  await email.setValue('pessoa.teste@siga.example')
  await wrapper.get('select').setValue('TITULAR')
  const [password, confirmPassword] = wrapper.findAll('input[type=password]')
  expect(password.attributes('minlength')).toBe('8')
  expect(confirmPassword.attributes('minlength')).toBe('8')
  await password.setValue('sete123')
  await confirmPassword.setValue('sete123')
  await wrapper.get('form').trigger('submit')
  expect(wrapper.get('[role=alert]').text()).toContain('8 caracteres')
  await password.setValue('Senha001')
  await confirmPassword.setValue('Senha002')
  await wrapper.get('form').trigger('submit')
  expect(wrapper.get('[role=alert]').text()).toContain('confirmação')
  expect(fetchMock.mock.calls.some(([url]) => url === '/api/usuarios')).toBe(false)
  await confirmPassword.setValue('Senha001')
  await wrapper.get('button[aria-label="Mostrar confirmação da senha"]').trigger('click')
  expect(confirmPassword.attributes('type')).toBe('text')
  expect(password.attributes('type')).toBe('password')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.get('[role=status]').text()).toContain('pessoa.teste@siga.example')
  expect((password.element as HTMLInputElement).value).toBe('')
  expect((confirmPassword.element as HTMLInputElement).value).toBe('')
  expect(confirmPassword.attributes('type')).toBe('password')
  wrapper.unmount()
})

it('apresenta indicadores do chatbot sem provedor externo', async () => {
  const conversation = { id: 'ficticia', titulo: 'Nova conversa', fixada: false, arquivada: false,
    atualizada_em: '2026-12-07T13:00:00Z', mensagens: [], anexos: [], anteriores: null }
  fetchMock.mockImplementation((url: string) => {
    if (url.endsWith('/me')) return answer(user)
    if (url.endsWith('/chat/estado')) return answer({ configurado: false, modelo: null, provedor: 'local', ferramentas: [] })
    if (url.includes('/conversas?')) return answer({ itens: [], mais: false })
    if (url.endsWith('/mensagens')) return Promise.resolve(new Response(JSON.stringify({
      evento: 'mensagem', titulo: 'Total de patrimônios', mensagem: { id: 1, pergunta: 'Qual é o total de patrimônios?', estado: 'CONCLUIDA',
        resposta: { texto: 'Indicadores calculados pelo SIGA.', dados: [{ rotulo: 'Total de patrimônios', valor: 51, unidade: 'bens' }] } },
    }) + '\n'))
    return answer(conversation)
  })
  const { global } = await setup('/analise')
  const wrapper = mount(Intelligence, { global })
  await flushPromises()
  expect(wrapper.text()).toContain('Consultas e análises locais disponíveis')
  await wrapper.get('textarea').setValue('Qual é o total de patrimônios?')
  await wrapper.get('form[aria-label="Enviar mensagem"]').trigger('submit')
  await flushPromises()
  expect(wrapper.get('table').text()).toContain('51 bens')
  expect(wrapper.get('h2').text()).toBe('Total de patrimônios')
  wrapper.unmount()
})

it('abre o cadastro pelo link da tela de login sem pedir autenticação', async () => {
  const { router, global } = await setup('/entrar')
  const login = mount(Login, { global })
  const link = login.get('a[href="/cadastro"]')
  expect(link.text()).toContain('cadastrar')
  await router.push('/cadastro')
  expect(router.currentRoute.value.name).toBe('account-access')
  const page = mount(AccountAccess, { global })
  expect(page.get('h1').text()).toBe('Cadastro de usuário')
  expect(page.get('a[href="/entrar"]').text()).toContain('Voltar para o login')
  expect(fetchMock).not.toHaveBeenCalled()
  page.unmount()
  login.unmount()
})

it('abre detalhes dos cards com o recorte aplicado e mantém a atividade no escopo da equipe', async () => {
  const summary = {
    ...data, total: 5, descartados: 1, valor_aquisicao: '125.50', sem_valor: 2, setores: 1,
    atividade: [{ mes: '2026-12', cadastros: 9, edicoes: 4, planilhas: 0, bens_importados: 0, conferencias: 1 }],
    distribuicoes: { ...data.distribuicoes, setores: [
      { nome: 'Laboratório', chave: 4, total: 5, percentual: 100 },
    ] },
  }
  fetchMock.mockImplementation((url: string) => url.endsWith('/me') ? answer(user)
    : url.endsWith('/referencias') ? answer(references) : answer(summary))
  const { global } = await setup('/relatorios')
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() }))
  vi.stubGlobal('IntersectionObserver', class {
    observe() {}
    disconnect() {}
  })
  const wrapper = mount(Dashboard, { global, attachTo: document.body })
  await flushPromises()
  const dialog = document.querySelector<HTMLDialogElement>('.report-dialog')!
  dialog.showModal = () => { dialog.open = true }
  dialog.close = () => { dialog.open = false; dialog.dispatchEvent(new Event('close')) }
  try {
    const total = wrapper.findAll('.metric button')[0]
    await total.trigger('click')
    await flushPromises()
    expect(dialog.open).toBe(true)
    expect(dialog.textContent).toContain('Descartados na ficha atual')
    expect(dialog.textContent).toContain('20%')
    dialog.close()
    await wrapper.findAll('.metric button')[1].trigger('click')
    await flushPromises()
    expect(dialog.textContent).toContain('R$ 125,50')
    expect(dialog.textContent).toContain('Bens sem valor')
    dialog.close()
    await wrapper.findAll('select')[1].setValue('4')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    await wrapper.get('[aria-label="Detalhes de Patrimônios por setor"]').trigger('click')
    await flushPromises()
    expect(dialog.textContent).toContain('Recorte: Laboratório')
    expect(dialog.querySelector('a')?.getAttribute('href')).toContain('setor_id=4')
    dialog.close()
    await wrapper.get('[aria-label="Detalhes de Atividade da equipe · Cadastros"]').trigger('click')
    await flushPromises()
    expect(dialog.textContent).toContain('Recorte: toda a equipe')
    expect(dialog.textContent).toContain('2026-12')
  } finally {
    wrapper.unmount()
    vi.unstubAllGlobals()
  }
})

it('permite ao titular excluir pelo detalhe do setor e voltar à lista', async () => {
  fetchMock.mockImplementation((url: string, options?: RequestInit) => {
    if (url.endsWith('/me')) return answer({ ...user, perfil: 'TITULAR' })
    if (url.endsWith('/referencias')) return answer(references)
    if (options?.method === 'DELETE') return Promise.resolve(new Response(null, { status: 204 }))
    if (url.includes('/setores/resumo')) return answer([])
    return answer({ total: 0, itens: [] })
  })
  const { global, router } = await setup('/patrimonios/setor/4')
  const wrapper = mount(Assets, { global })
  await flushPromises()
  const dialog = wrapper.get('dialog').element as HTMLDialogElement
  dialog.showModal = () => { dialog.open = true }
  dialog.close = () => { dialog.open = false }
  try {
    await wrapper.get('.page-heading button[aria-haspopup="dialog"]').trigger('click')
    expect(dialog.open).toBe(true)
    expect(dialog.textContent).toContain('Excluir Laboratório?')
    await wrapper.get('#remove-sector-password').setValue('senha-ficticia')
    await wrapper.get('dialog form').trigger('submit')
    await flushPromises()
    expect(fetchMock).toHaveBeenCalledWith('/api/setores/4', expect.objectContaining({
      method: 'DELETE', body: JSON.stringify({ senha: 'senha-ficticia' }),
    }))
    expect(router.currentRoute.value.path).toBe('/patrimonios')
    expect(wrapper.text()).toContain('Setor excluído.')
  } finally {
    wrapper.unmount()
  }
})

it('solicita o segundo fator antes de liberar a navegação', async () => {
  fetchMock.mockImplementation((url: string) => {
    if (url === '/api/auth/login') return answer({ segundo_fator: true, desafio: 'desafio-ficticio' })
    if (url === '/api/auth/login/segundo-fator') return answer(user)
    return answer({})
  })
  const { global, router } = await setup('/entrar')
  const wrapper = mount(Login, { global })
  try {
    await wrapper.get('input[type=email]').setValue('estagiario.demo@siga.example')
    await wrapper.get('#login-password').setValue('senha-ficticia')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/entrar')
    expect(wrapper.find('#login-password').exists()).toBe(false)
    await wrapper.get('input[autocomplete=one-time-code]').setValue('123456')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(fetchMock).toHaveBeenCalledWith('/api/auth/login/segundo-fator', expect.objectContaining({
      method: 'POST', body: JSON.stringify({ desafio: 'desafio-ficticio', codigo: '123456' }),
    }))
    expect(router.currentRoute.value.path).toBe('/')
  } finally {
    wrapper.unmount()
  }
})

it('fixa pelo alfinete e exclui a conversa somente após confirmar', async () => {
  let pinned = false
  let deleted = false
  const conversation = () => ({ id: 'conversa-local', titulo: 'Consulta do estoque', fixada: pinned,
    arquivada: false, atualizada_em: '2026-12-07T15:00:00Z', mensagens: [], anexos: [], anteriores: null })
  fetchMock.mockImplementation((url: string, options?: RequestInit) => {
    if (url.endsWith('/me')) return answer(user)
    if (url.endsWith('/chat/estado')) return answer({ configurado: false, modelo: null, provedor: 'local', ferramentas: [] })
    if (url.includes('/conversas?')) return answer({ itens: deleted ? [] : [conversation()], mais: false })
    if (options?.method === 'PUT') { pinned = true; return answer(conversation()) }
    if (options?.method === 'DELETE') { deleted = true; return Promise.resolve(new Response(null, { status: 204 })) }
    return answer(conversation())
  })
  const { global } = await setup('/analise')
  const wrapper = mount(Intelligence, { global })
  try {
    await flushPromises()
    await wrapper.get('.chat-pin').trigger('click')
    await flushPromises()
    expect(wrapper.get('.chat-pin').attributes('aria-pressed')).toBe('true')
    expect(wrapper.text()).toContain('Fixadas')
    await wrapper.get('.chat-conversation').trigger('click')
    await flushPromises()
    await wrapper.get('button[aria-expanded="false"]').trigger('click')
    expect(deleted).toBe(false)
    const confirmation = wrapper.findAll('button').find(button => button.text() === 'Confirmar exclusão')
    expect(confirmation).toBeDefined()
    await confirmation!.trigger('click')
    await flushPromises()
    expect(deleted).toBe(true)
    expect(wrapper.text()).toContain('Conversa excluída.')
    expect(wrapper.find('.chat-conversation').exists()).toBe(false)
  } finally {
    wrapper.unmount()
  }
})

it('conserva o recorte aplicado na paginação e nos links das fichas', async () => {
  fetchMock.mockImplementation((url: string) => url.endsWith('/me') ? answer(user)
    : url.endsWith('/referencias') ? answer(references)
    : answer({ total: 22, itens: [{ id: 2, setor_id: 4, nome: 'Projetor', numero_patrimonio: '0002', valor_aquisicao: null }] }))
  const { global, router } = await setup('/patrimonios/setor/4')
  const wrapper = mount(Assets, { global })
  await flushPromises()
  await wrapper.get('input').setValue('Projetor')
  await wrapper.findAll('select')[0].setValue('numero_patrimonio')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(router.currentRoute.value.query).toEqual({ q: 'Projetor', ordem: 'numero_patrimonio' })
  expect(wrapper.get('a[href^="/patrimonios/2?"]').attributes('href')).toContain('q=Projetor')
  await wrapper.findAll('select')[0].setValue('valor_aquisicao')
  await wrapper.get('button[aria-label="Próxima página"]').trigger('click')
  await flushPromises()
  expect(fetchMock.mock.lastCall?.[0]).toContain('ordem=numero_patrimonio')
  expect(fetchMock.mock.lastCall?.[0]).toContain('pagina=2')
  const clear = wrapper.findAll('button').find(button => button.text() === 'Limpar filtros')
  expect(clear).toBeDefined()
  await clear!.trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.query).toEqual({})
  expect(fetchMock.mock.lastCall?.[0]).toContain('pagina=1')
  expect(fetchMock.mock.lastCall?.[0]).toContain('ordem=nome')
  wrapper.unmount()
})

it('não apresenta confirmação de cadastro baseada apenas na URL', async () => {
  fetchMock.mockImplementation((url: string) => url.endsWith('/me') ? answer(user)
    : url.endsWith('/referencias') ? answer(references) : answer({ id: 2, nome: 'Projetor', numero_patrimonio: '0002' }))
  const { global } = await setup('/patrimonios/2?salvo=novo')
  const wrapper = mount(AssetPage, { global })
  await flushPromises()
  expect(wrapper.text()).toContain('Projetor')
  expect(wrapper.text()).not.toContain('Patrimônio cadastrado.')
  wrapper.unmount()
})

it('mostra o acesso às Conquistas antes da adesão e o saldo após a adesão', async () => {
  fetchMock.mockImplementation((url: string) => {
    if (url === '/api/auth/me') return answer(user)
    if (url === '/api/conquistas/estado') return answer({ ativo: true, administracao: false })
    return answer({ participar: false, xp: 0, nivel: 1, progresso: 0 })
  })
  const { global } = await setup()
  const header = mount(ExperienceHeader, { global })
  await flushPromises()
  const entry = header.get('a[aria-label="Participar do programa Conquistas"]')
  expect(entry.text()).toBe('Ativar XP')
  expect(entry.attributes('href')).toBe('/perfil?aba=conquistas')
  const state = useConquests()
  state.profile!.participar = true
  await flushPromises()
  expect(header.get('button.xp-trigger').text()).toContain('0 XP')
  expect(header.find('a.xp-trigger').exists()).toBe(false)
  header.unmount()
})

it.each(['TITULAR', 'ESTAGIARIO'])('permite a %s cadastrar depósito e recuperar um erro de rede', async perfil => {
  const emptyStock = { depositos: [], grupos: [], bens: [], registros: [] }
  const deposit = { id: 8, nome: 'Depósito QA', localizacao: 'Sala QA', ativo: true }
  const keys: string[] = []
  fetchMock.mockImplementation((url: string, options: RequestInit) => {
    if (url === '/api/auth/me') return answer({ ...user, perfil })
    if (url === '/api/estoque/historico') return answer({ eventos: [], proximo: null })
    if (url === '/api/estoque/depositos') {
      const body = JSON.parse(String(options.body))
      expect(body).toMatchObject({ nome: deposit.nome, localizacao: deposit.localizacao, ativo: true })
      keys.push(body.chave)
      if (keys.length === 1) return Promise.reject(new TypeError('Conexão interrompida'))
      return answer({ recurso_id: deposit.id })
    }
    return answer(keys.length === 2 ? { ...emptyStock, depositos: [deposit] } : emptyStock)
  })
  const { global } = await setup('/estoque')
  const wrapper = mount(Stock, { global })
  await flushPromises()
  expect(wrapper.text()).toContain('Nenhum bem vinculado ao estoque.')
  await wrapper.get('#stock-deposit-name').setValue(deposit.nome)
  await wrapper.get('#stock-deposit-location').setValue(deposit.localizacao)
  const form = wrapper.get('form:has(#stock-deposit-name)')
  await form.trigger('submit')
  await flushPromises()
  expect(wrapper.get('[role="alert"]').text()).toContain('Conexão indisponível')
  expect(wrapper.find('[data-signal="success"][role="status"]').exists()).toBe(false)
  expect(wrapper.get<HTMLInputElement>('#stock-deposit-name').element.value).toBe(deposit.nome)
  await form.trigger('submit')
  await flushPromises()
  expect(keys).toHaveLength(2)
  expect(keys[0]).toBe(keys[1])
  expect(wrapper.get('[role="status"]').text()).toBe('Operação registrada.')
  expect(wrapper.text()).toContain('Depósito QA · Ativo')
  wrapper.unmount()
})

it('apresenta os estados do histórico de estoque em uma tabela legível', async () => {
  fetchMock.mockImplementation((url: string) => {
    if (url === '/api/auth/me') return answer(user)
    if (url === '/api/estoque/historico') return answer({ proximo: null, eventos: [{
      id: 42, acao: 'CONFIRMAR', autor: 'Responsável QA', ocorrido_em: '2026-12-09T12:00:00Z',
      registro_id: 8, justificativa: 'Conferência concluída.',
      antes: { tipo: 'SAIDA', estado: 'PENDENTE', dados: { grupo_id: 3, bem_ids: [9] },
        bens: { 9: { grupo_id: 3, disponivel: true } } },
      depois: { tipo: 'SAIDA', estado: 'CONFIRMADO', dados: { grupo_id: 3, bem_ids: [9] }, bens: { 9: null } },
    }] })
    return answer({ depositos: [{ id: 1, nome: 'Depósito QA', ativo: true }],
      grupos: [{ id: 3, nome: 'Equipamentos', deposito_id: 1, ativo: true, minimo: 0, disponiveis: 0 }],
      bens: [], registros: [] })
  })
  const { global } = await setup('/estoque')
  const wrapper = mount(Stock, { global })
  await flushPromises()
  const navigation = wrapper.get('nav[aria-label="Seções do estoque"]')
  expect(navigation.get('a[href="#estoque-historico"]').text()).toBe('Histórico')
  expect(wrapper.get('#estoque-historico').text()).toContain('Histórico de estoque')
  const labels = wrapper.get('[aria-label="Estados do evento 42"]').findAll('tbody tr').map(row =>
    row.findAll('th, td').map(cell => cell.text()))
  expect(labels).toContainEqual(['Situação', 'Pendente', 'Confirmado'])
  expect(labels).toContainEqual(['Bem #9', 'Depósito QA / Equipamentos · Disponível', 'Sem vínculo com o estoque'])
  expect(wrapper.text()).toContain('Justificativa · Conferência concluída.')
  expect(wrapper.find('pre').exists()).toBe(false)
  wrapper.unmount()
})
