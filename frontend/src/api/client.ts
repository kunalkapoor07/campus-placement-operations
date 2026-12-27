import type { components } from './schema'

type Schemas = components['schemas']
export type ApplicationRow = Schemas['ApplicationRow']
export type ApplicationDetail = Schemas['ApplicationDetail']
export type ActionOption = Schemas['ActionOption']
export type ActionRequest = Schemas['ActionRequest']
export type CurrentUser = Schemas['CurrentUser']
export type DriveRow = Schemas['DriveRow']
export type DriveDetail = Schemas['DriveDetail']
export type FunnelReport = Schemas['FunnelReport']
export type ImportPreview = Schemas['ImportPreview']
export type ImportResult = Schemas['ImportResult']
export type Meta = Schemas['Meta']
export type Overview = Schemas['Overview']
export type ReportBundle = Schemas['ReportBundle']
export type SampleFile = Schemas['SampleFile']
export type SessionInfo = Schemas['SessionInfo']
export type Stage = Schemas['Stage']
export type TurnaroundReport = Schemas['TurnaroundReport']
export type Page<T> = { items: T[]; total: number; page: number; page_size: number }

export type FieldProblem = { field: string; message: string }

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: unknown = null,
  ) {
    super(message)
  }
}

let csrfToken = ''
export function rememberCsrf(session: SessionInfo) {
  csrfToken = session.user?.csrf_token ?? ''
}

export type Query = Record<string, string | number | null | undefined>

export function withQuery(path: string, query: Query = {}) {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== null && value !== undefined && value !== '') params.set(key, String(value))
  }
  const text = params.toString()
  return text ? `${path}?${text}` : path
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  let response: Response
  try {
    response = await fetch(path, init)
  } catch {
    throw new ApiError(0, 'offline', 'The server could not be reached. Check your connection.')
  }
  if (response.ok) return response
  const body = (await response.json().catch(() => null)) as {
    error?: { code: string; message: string; details: unknown }
  } | null
  throw new ApiError(
    response.status,
    body?.error?.code ?? 'unexpected',
    body?.error?.message ?? 'Something went wrong on the server. Try again.',
    body?.error?.details,
  )
}

export async function get<T>(path: string, query?: Query, signal?: AbortSignal): Promise<T> {
  return (await send(withQuery(path, query), { signal })).json() as Promise<T>
}

export async function getText(path: string): Promise<string> {
  return (await send(path)).text()
}

export async function write<T>(
  method: 'POST' | 'DELETE',
  path: string,
  body?: FormData | object,
): Promise<T> {
  const headers: Record<string, string> = { 'X-CSRF-Token': csrfToken }
  const isForm = body instanceof FormData
  if (body && !isForm) headers['Content-Type'] = 'application/json'
  const response = await send(path, {
    method,
    headers,
    body: isForm ? body : body && JSON.stringify(body),
  })
  return response.json() as Promise<T>
}
