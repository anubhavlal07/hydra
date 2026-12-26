import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import Devices from "@/components/Devices";
import { mockApi } from "./api-mock";
import { blackouts, devices, health, nativeDns, rewrites } from "./fixtures";
import { phoneWidth, reducedMotion } from "./media";

const noop = () => {};

const running = blackouts({
  blackouts: [
    {
      tag: "kids",
      days: [],
      starts_at: "",
      ends_at: "",
      active: true,
      source: "manual",
      until: null,
      scheduled: false,
      when: "",
    },
  ],
});

const routes = (over: Record<string, unknown> = {}) => ({
  "/api/devices": devices(),
  "/api/health": health(),
  "/api/rewrites": rewrites(),
  "/api/native-dns": nativeDns(),
  "/api/blackouts": blackouts(),
  ...over,
});

const row = () => screen.findByRole("button", { name: /Blackout.*Off/ });

describe("Blackout", () => {
  it("opens from its row and starts a timed blackout on a tag", async () => {
    phoneWidth();
    const user = userEvent.setup();
    const api = mockApi(routes({ "PUT /api/blackouts/kids": running }));

    render(<Devices onUnauthorized={noop} />);
    await user.click(await row());
    await user.click(await screen.findByRole("button", { name: /kids/ }));
    expect(screen.getByText("Reaches Pixel.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "1 hour" }));

    await waitFor(() =>
      expect(api.calls.find((call) => call.method === "PUT")?.body).toEqual({ minutes: 60 }),
    );
    expect(window.location.hash).toBe("#devices/blackout/kids");
  });

  it("has its own way back on a wide screen", async () => {
    reducedMotion();
    const user = userEvent.setup();
    mockApi(routes());

    render(<Devices onUnauthorized={noop} />);
    await user.click(await row());
    await user.click(await screen.findByRole("button", { name: "Back to Devices" }));

    expect(await row()).toBeInTheDocument();
  });

  it("shows no banner while nothing is running", async () => {
    reducedMotion();
    mockApi(routes());

    render(<Devices onUnauthorized={noop} />);
    await row();

    expect(screen.queryByRole("button", { name: /End blackout/ })).not.toBeInTheDocument();
  });

  it("announces a running blackout at the top and ends it from there", async () => {
    reducedMotion();
    const user = userEvent.setup();
    const api = mockApi(
      routes({ "/api/blackouts": running, "POST /api/blackouts/kids/end": blackouts() }),
    );

    render(<Devices onUnauthorized={noop} />);
    await user.click(await screen.findByRole("button", { name: "End blackout for kids" }));

    await waitFor(() =>
      expect(api.calls.some((call) => call.path === "/api/blackouts/kids/end")).toBe(true),
    );
  });
});
