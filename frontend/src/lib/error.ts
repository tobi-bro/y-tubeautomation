/**
 * Centralized error-to-string utility for TOBI SHORTS STUDIO.
 *
 * Handles Axios errors, FastAPI AppError envelopes ({ error: { message, details } }),
 * FastAPI HTTPException ({ detail }), Pydantic v2 validation arrays, plain Errors,
 * and strings — never returning a raw object.
 */

export interface PydanticErrorItem {
  type: string;
  loc: Array<string | number>;
  msg: string;
  input: unknown;
  ctx?: unknown;
}

export interface FastApiErrorBody {
  detail?: string | PydanticErrorItem | PydanticErrorItem[] | unknown;
  error?: {
    code?: string;
    message?: string;
    details?: Array<{ field?: string; message?: string }> | unknown;
  };
}

interface AxiosLikeError {
  response?: {
    data?: FastApiErrorBody;
    status?: number;
  };
  message?: string;
}

export function errorToString(error: unknown): string {
  if (error == null) {
    return "An unexpected error occurred.";
  }

  if (typeof error === "string") {
    return error || "An unexpected error occurred.";
  }

  // Check Axios response payload BEFORE `instanceof Error` because AxiosError extends Error
  if (typeof error === "object" && "response" in error) {
    const axiosLike = error as AxiosLikeError;
    const data = axiosLike.response?.data;

    if (data?.error?.message) {
      if (Array.isArray(data.error.details) && data.error.details.length > 0) {
        const parts = data.error.details
          .map((d: any) => (d?.field ? `${d.field}: ${d.message}` : d?.message))
          .filter(Boolean);
        if (parts.length > 0) return `${data.error.message} (${parts.join("; ")})`;
      }
      return data.error.message;
    }

    if (data?.detail != null) {
      return detailToString(data.detail);
    }

    if (typeof axiosLike.message === "string" && axiosLike.message) {
      return axiosLike.message;
    }
    return "Request failed.";
  }

  if (error instanceof Error) {
    return error.message || "An unexpected error occurred.";
  }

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
