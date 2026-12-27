import { describe, expect, it } from "vitest";
import { validateAmount, validateDob, validateName, validatePhone } from "./validate";
import { errorMessage, money } from "./api";

describe("validation", () => {
  it("phone", () => {
    expect(validatePhone("9876543210")).toBeNull();
    expect(validatePhone("+91 98765 43210")).toBeNull();
    expect(validatePhone("12345")).not.toBeNull();
  });
  it("name", () => { expect(validateName("Asha K")).toBeNull(); expect(validateName("A1")).not.toBeNull(); });
  it("dob", () => { expect(validateDob("2000-01-01")).toBeNull(); expect(validateDob("2099-01-01")).not.toBeNull(); expect(validateDob("2015-01-01")).not.toBeNull(); });
  it("amount", () => { expect(validateAmount("100")).toBeNull(); expect(validateAmount("0")).not.toBeNull(); expect(validateAmount("500", 100)).not.toBeNull(); expect(validateAmount("1.234")).not.toBeNull(); });
  it("maps API errors", () => {
    expect(errorMessage({ detail: "Nope" }, 400).message).toBe("Nope");
    expect(errorMessage({ errors: [{ field: "phone", message: "bad" }] }, 422).message).toBe("phone: bad");
    expect(errorMessage({ detail: { message: "Conflict", violations: ["a", "b"] } }, 409).message).toBe("Conflict: a; b");
  });
});

describe("money", () => {
  it("puts the sign before the rupee symbol", () => {
    expect(money(-61961)).toBe("−₹61,961");
    expect(money("5250.5")).toBe("₹5,250.5");
    expect(money(null)).toBe("—");
  });
});
