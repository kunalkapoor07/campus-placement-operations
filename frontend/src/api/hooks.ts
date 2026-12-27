import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  type ActionRequest,
  type ApplicationDetail,
  get,
  type Meta,
  type Query,
  rememberCsrf,
  type SessionInfo,
  write,
} from './client'

export function useMeta() {
  return useQuery({ queryKey: ['meta'], queryFn: () => get<Meta>('/api/meta') })
}

export function useSession() {
  const query = useQuery({
    queryKey: ['session'],
    queryFn: async () => {
      const session = await get<SessionInfo>('/api/session')
      rememberCsrf(session)
      return session
    },
    staleTime: Infinity,
  })
  return { user: query.data?.user ?? null, ready: !query.isPending }
}

/** A read that keeps the previous result on screen while filters change. */
export function useApi<T>(path: string, query?: Query) {
  return useQuery({
    queryKey: ['data', path, query],
    queryFn: ({ signal }) => get<T>(path, query, signal),
    placeholderData: keepPreviousData,
  })
}

export function useApplication(id: number | null) {
  return useQuery({
    queryKey: ['data', 'application', id],
    queryFn: ({ signal }) => get<ApplicationDetail>(`/api/applications/${id}`, {}, signal),
    enabled: id !== null,
  })
}

export function useApplicationAction(id: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: ActionRequest) =>
      write<ApplicationDetail>('POST', `/api/applications/${id}/actions`, body),
    onSuccess: async (detail) => {
      client.setQueryData(['data', 'application', id], detail)
      await refreshRecords(client)
    },
  })
}

/** Counts, queues and reports all derive from the same records, so refresh them together. */
export function refreshRecords(client: ReturnType<typeof useQueryClient>) {
  return Promise.all([
    client.invalidateQueries({ queryKey: ['data'] }),
    client.invalidateQueries({ queryKey: ['meta'] }),
  ])
}

export function useSignIn() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: { username: string; password: string }) =>
      write<SessionInfo>('POST', '/api/session', body),
    onSuccess: (session) => {
      rememberCsrf(session)
      client.setQueryData(['session'], session)
      return refreshRecords(client)
    },
  })
}

export function useSignOut() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => write<SessionInfo>('DELETE', '/api/session'),
    onSettled: () => {
      rememberCsrf({ user: null })
      client.setQueryData(['session'], { user: null })
      return refreshRecords(client)
    },
  })
}
