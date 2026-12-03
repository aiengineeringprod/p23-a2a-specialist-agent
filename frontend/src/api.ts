import type { ApiError } from "./types";

export class ApiFailure extends Error {
  constructor(public status: number, public code: string, public requestId: string, message: string) {
    super(message);
  }
}

/** Call the REST API with the in-memory key. Errors use the shared {error, request_id} envelope. */
export async function apiFetch<T>(path: string, apiKey: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { Accept: "application/json", "X-API-Key": apiKey, ...(init.headers ?? {}) },
  });
  const text = await response.text();
  const body = text ? (JSON.parse(text) as unknown) : null;
  if (!response.ok) {
    const envelope = (body ?? {}) as Partial<ApiError>;
    throw new ApiFailure(
      response.status,
      envelope.error?.code ?? "HTTP_ERROR",
      envelope.request_id ?? "",
      envelope.error?.message ?? `Request failed with ${response.status}`,
    );
  }
  return body as T;
}
