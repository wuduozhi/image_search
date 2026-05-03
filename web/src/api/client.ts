import axios from 'axios'

export const api = axios.create({
  baseURL: '',
  timeout: 120_000,
})

export type ApiResp<T> = { code: number; msg: string; data: T }

export function unwrap<T>(body: ApiResp<T>): T {
  if (body.code !== 0) {
    throw new Error(body.msg || `code ${body.code}`)
  }
  return body.data as T
}
