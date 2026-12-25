import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import Blackout from "@/components/Blackout";
import { mockApi } from "./api-mock";
import { blackouts } from "./fixtures";
import { reducedMotion } from "./media";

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

describe("Blackout", () => {
  it("starts a timed blackout on a tag", async () => {
    reducedMotion();
    const user = userEvent.setup();
    const api = mockApi({
      "/api/blackouts": blackouts(),
      "PUT /api/blackouts/kids": running,
    });

    render(<Blackout onUnauthorized={noop} />);
    await user.click(await screen.findByRole("button", { name: /kids/ }));
    expect(screen.getByText("Reaches Pixel.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "1 hour" }));

    await waitFor(() =>
      expect(api.calls.find((call) => call.method === "PUT")?.body).toEqual({ minutes: 60 }),
    );
  });

  it("shows a running blackout and ends it", async () => {
    reducedMotion();
    const user = userEvent.setup();
    const api = mockApi({
      "/api/blackouts": running,
      "POST /api/blackouts/kids/end": blackouts(),
    });

    render(<Blackout onUnauthorized={noop} />);
    expect(await screen.findByText("Blacked out until you end it")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /kids/ }));
    await user.click(screen.getByRole("button", { name: "End blackout" }));

    await waitFor(() =>
      expect(api.calls.some((call) => call.path === "/api/blackouts/kids/end")).toBe(true),
    );
  });
});
