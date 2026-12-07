export interface User {
  nome_exibicao?: string | null
  avatar_chave?: string | null
  id: number
  nome: string
  perfil: 'TITULAR' | 'ESTAGIARIO'
  demonstracao: boolean
}

export interface AssetInput {
  numero_patrimonio: string
  nome: string
  descricao: string | null
  categoria_id: number | null
  fabricante: string | null
  modelo: string | null
  numero_serie: string | null
  data_aquisicao: string | null
  valor_aquisicao: string | null
  estado_conservacao: string | null
  predio_id: number | null
  setor_id: number | null
  sala_id: number | null
  responsavel: string | null
  situacao: string | null
}

export interface Asset extends AssetInput {
  id: number
  versao: number
  criado_em: string
  atualizado_em: string
  xp_concedido?: number
}

export interface Reference { id: number; nome: string }
export interface References {
  categoria_id: Reference[]
  predio_id: Reference[]
  setor_id: (Reference & { predio_id?: number | null })[]
  sala_id: (Reference & { predio_id: number })[]
  setores_escrita: number[]
  estados: string[]
}

export interface Point { cor?: 'descarte' | 'conservacao-bom' | 'conservacao-regular' | 'conservacao-ruim' | 'conservacao-ausente'; chave?: number | string | null; nome: string; total: number; percentual?: number; ausente?: boolean }
export interface TeamMonth {
  mes: string
  cadastros: number
  edicoes: number
  planilhas: number
  bens_importados: number
  conferencias: number
}
export interface Dashboard {
  descartados: number
  atividade: TeamMonth[]
  total: number
  valor_aquisicao: string | null
  sem_valor: number
  categorias: number
  setores: number
  distribuicoes: Record<'categorias' | 'setores' | 'predios' | 'conservacao', Point[]>
  evolucao: Point[]
}
