export class ApiError extends Error {
  constructor(public status: number, message: string, public fields: string[] = [], public recordId?: number) {
    super(message)
  }
}

let sessionGeneration = 0

export function advanceSessionGeneration() {
  sessionGeneration++
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const generation = sessionGeneration
  let response: Response
  try {
    response = await fetch('/api' + path, {
      ...options,
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', ...options.headers },
    })
  } catch {
    throw new ApiError(0, 'Conexão indisponível. Tente novamente.')
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    if (response.status === 401 && generation === sessionGeneration && !path.startsWith('/auth/login')) {
      window.dispatchEvent(new Event('siga:expired'))
    }
    const detail = typeof data?.detail === 'string' ? data.detail : data?.detail?.mensagem
    const message = response.status === 500 || (response.status >= 500 && !detail)
      ? 'O serviço está indisponível. Tente novamente.'
      : detail === 'Not Found' ? 'Recurso não encontrado.'
      : detail === 'Method Not Allowed' ? 'Operação indisponível neste endereço.'
        : detail || 'Não foi possível concluir a operação.'
    throw new ApiError(response.status, message, data?.campos ?? [],
      data?.detail?.registro_id ?? undefined)
  }
  if (response.status === 204) return undefined as T
  try {
    return await response.json() as T
  } catch {
    throw new ApiError(response.status, 'O serviço retornou uma resposta inválida. Tente novamente.')
  }
}

export function query(filters: Record<string, string | number | null>) {
  return new URLSearchParams(Object.entries(filters)
    .filter(([, value]) => value !== '' && value !== null)
    .map(([key, value]) => [key, String(value)])).toString()
}
