import { describe, it, expect } from "vitest";
import { errorToString } from "@/lib/error";

describe("errorToString", () => {
  it("extracts AppError envelope message and details", () => {
    const err = {
      response: {
        status: 400,
        data: {
          error: {
            code: "validation_error",
            message: "Request validation failed",
            details: [{ field: "body.url", message: "Invalid URL" }],
          },
        },
      },
    };
    expect(errorToString(err)).toBe("Request validation failed (body.url: Invalid URL)");
  });

  it("extracts Pydantic v2 detail arrays without returning [object Object]", () => {
    const err = {
      response: {
        status: 422,
        data: {
          detail: [{ type: "value_error", loc: ["body", "email"], msg: "Invalid email", input: "bad" }],
        },
      },
    };
    expect(errorToString(err)).toBe("Invalid email (body > email)");
  });

  it("handles plain Error and string safely", () => {
    expect(errorToString(new Error("Boom"))).toBe("Boom");
    expect(errorToString("Simple error")).toBe("Simple error");
    expect(errorToString(null)).toBe("An unexpected error occurred.");
  });
});
