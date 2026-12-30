const API_BASE_URL = import.meta.env.VITE_API_URL ?? '';

export async function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, { signal });
  if (!response.ok) {
    throw new Error(`GET ${path} failed with ${response.status}`);
  }
  return (await response.json()) as T;
}

let pendingWrites = 0;

/** Whether a change is being saved right now — the automatic refresh waits for it. */
export function hasPendingWrites(): boolean {
  return pendingWrites > 0;
}

async function sendJson<T>(
  method: 'POST' | 'PATCH' | 'PUT' | 'DELETE',
  path: string,
  body?: unknown,
): Promise<T> {
  pendingWrites += 1;
  try {
    return await sendJsonRequest<T>(method, path, body);
  } finally {
    pendingWrites -= 1;
  }
}

async function sendJsonRequest<T>(method: 'POST' | 'PATCH' | 'PUT' | 'DELETE', path: string, body?: unknown): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    // FastAPI puts a readable reason into `detail` (a string for HTTPException).
    const detail = await response
      .json()
      .then((body: { detail?: unknown }) => (typeof body.detail === 'string' ? body.detail : null))
      .catch(() => null);
    throw new Error(detail ?? `${method} ${path} failed with ${response.status}`);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export function apiPost<T>(path: string, body?: unknown): Promise<T> {
  return sendJson<T>('POST', path, body);
}

export function apiPatch<T>(path: string, body?: unknown): Promise<T> {
  return sendJson<T>('PATCH', path, body);
}

export function apiPut<T>(path: string, body?: unknown): Promise<T> {
  return sendJson<T>('PUT', path, body);
}

export function apiDelete<T>(path: string): Promise<T> {
  return sendJson<T>('DELETE', path);
}
