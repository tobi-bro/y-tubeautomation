/**
 * Centralized error-to-string utility for TOBI SHORTS STUDIO.
 *
 * Converts any error value - Axios errors, FastAPI/Pydantic validation error
 * arrays (objects with keys { type, loc, msg, input }), plain JS Errors,
 * strings, null/undefined - into a safe, human-readable string that can be
 * rendered directly in JSX without triggering
 * "Objects are not valid as a React child".
 *
 * Never returns the raw object or array.
 */

export interface PydanticErrorItem {
  type: string;
  loc: Array<string | number>;
  msg: string;
  input: unknown;
  ctx?: unknown;
}

export interface FastApiErrorBody {
  detail: string | PydanticErrorItem | PydanticErrorItem[] | unknown;
}

/** Duck-typed Axios error shape (keeps this util free of a hard axios import). */
interface AxiosLikeError {
  response?: {
    data?: FastApiErrorBody;
    status?: number;
  };
  message?: string;
}

/**
 * Convert any error value into a safe, single-line string.
 *
 * - string errors: returned as-is
 * - FastAPI detail strings: returned as-is
 * - FastAPI validation arrays: each item's human-readable `msg` (optionally
 *   with the `loc` path) is extracted and joined; raw objects are never rendered
 * - Axios errors: pulls `response.data.detail`, then falls back to `message`
 * - unknown JS errors / Error instances: uses `.message`
 * - null / undefined: generic fallback message
 */
export function errorToString(error: unknown): string {
  if (error == null) {
    return "An unexpected error occurred.";
  }

  if (typeof error === "string") {
    return error || "An unexpected error occurred.";
  }

  if (error instanceof Error) {
    return error.message || "An unexpected error occurred.";
  }

  // Axios-like errors: { response: { data: { detail } }, message }
  if (typeof error === "object" && "response" in error) {
    const axiosLike = error as AxiosLikeError;
    const detail = axiosLike.response?.data?.detail;
    if (detail != null) {
      return detailToString(detail);
    }
    if (typeof axiosLike.message === "string" && axiosLike.message) {
      return axiosLike.message;
    }
    return "Request failed.";
  }

  // Plain objects: a single Pydantic validation item or unknown payload
  if (typeof error === "object") {
    return detailToString(error);
  }

  return String(error);
}

function detailToString(detail: unknown): string {
  if (detail == null) {
    return "An unexpected error occurred.";
  }

  if (typeof detail === "string") {
    return detail || "An unexpected error occurred.";
  }

  if (Array.isArray(detail)) {
    const parts = detail.map((item) => pydanticItemToString(item)).filter(Boolean);
    return parts.length > 0 ? parts.join("; ") : "An unexpected error occurred.";
  }

  return pydanticItemToString(detail);
}

/**
 * Render a single Pydantic v2 validation error item as a human-readable string.
 * Extracts `msg` and optionally the `loc` path. Never returns the raw object.
 */
function pydanticItemToString(item: unknown): string {
  if (item == null || typeof item !== "object") {
    return String(item);
  }

  const obj = item as Record<string, unknown>;
  const msg = obj.msg;

  let result = "";
  if (typeof msg === "string" && msg) {
    result = msg;
  } else if (typeof obj.type === "string" && obj.type) {
    result = obj.type;
  } else {
    result = "Validation error";
  }

  if (Array.isArray(obj.loc) && obj.loc.length > 0) {
    const path = obj.loc
      .map((part) => (part == null ? "" : String(part)))
      .filter(Boolean)
      .join(" > ");
    if (path) {
      result = `${result} (${path})`;
    }
  }

  return result;
}
