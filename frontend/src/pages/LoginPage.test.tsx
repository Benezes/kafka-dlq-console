import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { LoginPage } from "./LoginPage";

describe("LoginPage", () => {
  it("explains the product and submits credentials", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<LoginPage onSubmit={onSubmit} />);
    expect(screen.getByText(/Triage, repair, and replay/i)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/Password/i), "AdminPassw0rd!");
    await userEvent.click(screen.getByRole("button", { name: /Continue/i }));
    expect(onSubmit).toHaveBeenCalledWith("admin", "AdminPassw0rd!");
  });
});
