"use client";

import { Ban } from "lucide-react";
import { useState } from "react";

import { ApiError, endBlackout, scheduleBlackout, startBlackout } from "@/lib/api";
import { useIsPhone } from "@/lib/media";
import { useSection } from "@/lib/nav";
import type { BlackoutState, BlackoutsResponse } from "@/lib/types";
import type { ApiState } from "@/lib/useApi";
import { DayPicker } from "./RuleGroups";
import TimeRange from "./TimeRange";
import {
  BackButton,
  Badge,
  Button,
  ErrorNote,
  FieldHint,
  Group,
  Input,
  Row,
  RowBlock,
  Screen,
  ScreenHeader,
  Skeleton,
} from "./ui";

const QUICK = [
  { label: "15 minutes", minutes: 15 },
  { label: "1 hour", minutes: 60 },
  { label: "Until I end it", minutes: null },
];

const MAX_MINUTES = 7 * 24 * 60;

function moment(seconds: number, timeZone: string): string {
  return new Date(seconds * 1000).toLocaleString("en-GB", {
    weekday: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZone,
  });
}

function lasting(item: BlackoutState, timeZone: string): string {
  return item.until === null ? "until you end it" : `until ${moment(item.until, timeZone)}`;
}

function summarise(item: BlackoutState | undefined, timeZone: string): string {
  if (item?.active) return `Blacked out ${lasting(item, timeZone)}`;
  if (item?.scheduled) return `Scheduled ${item.when}`;
  return "Off";
}

function overview(state: ApiState<BlackoutsResponse>): string {
  const { data, error } = state;
  if (!data) return error ? "Status unavailable" : "Checking…";
  const active = data.blackouts.filter((item) => item.active);
  if (active.length === 1) return `${active[0].tag} on ${lasting(active[0], data.timezone)}`;
  if (active.length > 1) return `${active.length} tags blacked out`;
  const scheduled = data.blackouts.filter((item) => item.scheduled).length;
  if (scheduled > 0) return `${scheduled} ${scheduled === 1 ? "schedule" : "schedules"}`;
  return "Off";
}

function useWrite(onSaved: () => void, onUnauthorized: () => void) {
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState("");

  const run = async (work: () => Promise<unknown>) => {
    setBusy(true);
    setFailed("");
    try {
      await work();
      onSaved();
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) {
        onUnauthorized();
        return;
      }
      setFailed(cause instanceof Error ? cause.message : "That did not work");
    } finally {
      setBusy(false);
    }
  };

  return { busy, failed, run };
}

export function BlackoutRow({ state }: { state: ApiState<BlackoutsResponse> }) {
  const { open } = useSection("devices");

  return (
    <Row
      icon={<Ban />}
      title="Blackout"
      secondary={overview(state)}
      onClick={() => open("blackout")}
    />
  );
}

export function BlackoutBanner({
  state,
  onUnauthorized,
}: {
  state: ApiState<BlackoutsResponse>;
  onUnauthorized: () => void;
}) {
  const { open } = useSection("devices");
  const { busy, failed, run } = useWrite(state.refresh, onUnauthorized);
  const data = state.data;
  const active = data?.blackouts.filter((item) => item.active) ?? [];

  if (!data || active.length === 0) return null;

  return (
    <div
      role="status"
      className="flex min-w-0 flex-col gap-1.5 rounded-xl border border-danger bg-surface px-3 py-2"
    >
      {active.map((item) => (
        <div key={item.tag} className="flex min-w-0 items-center gap-2">
          <button
            type="button"
            onClick={() => open("blackout", item.tag)}
            className="min-h-11 min-w-0 flex-1 rounded-md text-left text-sm text-danger-ink outline-none focus-visible:outline-2 focus-visible:outline-accent"
          >
            <b>{item.tag}</b> blacked out {lasting(item, data.timezone)}
          </button>
          <Button
            size="sm"
            variant="danger"
            disabled={busy || !data.editable}
            aria-label={`End blackout for ${item.tag}`}
            onClick={() => run(() => endBlackout(item.tag))}
          >
            End
          </Button>
        </div>
      ))}
      {failed && <ErrorNote error={failed} />}
    </div>
  );
}

export function BlackoutScreen({
  state,
  tag,
  onUnauthorized,
}: {
  state: ApiState<BlackoutsResponse>;
  tag: string | undefined;
  onUnauthorized: () => void;
}) {
  const phone = useIsPhone();
  const { open, back } = useSection("devices");
  const { data, error, refresh } = state;
  const title = tag === undefined ? "Blackout" : `Blackout: ${tag}`;

  const header = phone ? (
    <ScreenHeader title={title} />
  ) : (
    <div className="flex min-w-0 items-center gap-2">
      <BackButton label={tag === undefined ? "Back to Devices" : "Back to Blackout"} onClick={back} />
      <h2 className="m-0 min-w-0 truncate text-lg font-semibold text-fg">{title}</h2>
    </div>
  );

  const body = () => {
    if (!data) {
      return error ? <ErrorNote error={error} onRetry={refresh} /> : <Skeleton className="h-35" />;
    }

    if (tag !== undefined) {
      return (
        <TagBlackout
          key={tag}
          tag={tag}
          data={data}
          onSaved={refresh}
          onUnauthorized={onUnauthorized}
        />
      );
    }

    const tags = [...new Set([...data.tags, ...data.blackouts.map((item) => item.tag)])].sort();

    return (
      <Group
        heading="Tags"
        footer="Refuses every name for all devices carrying a tag. Hydra's own addresses still resolve, and answers a device already holds last a little longer."
      >
        {tags.map((entry) => {
          const item = data.blackouts.find((row) => row.tag === entry);
          const count = data.devices[entry]?.length ?? 0;
          return (
            <Row
              key={entry}
              title={entry}
              secondary={`${summarise(item, data.timezone)} · ${count} ${count === 1 ? "device" : "devices"}`}
              trailing={item?.active ? <Badge tone="danger">on</Badge> : undefined}
              chevron
              onClick={() => open(entry)}
            />
          );
        })}

        {tags.length === 0 && (
          <RowBlock>
            <FieldHint>Tag a device first, then you can black out that tag here.</FieldHint>
          </RowBlock>
        )}
      </Group>
    );
  };

  return (
    <Screen className="max-w-2xl">
      {header}
      {body()}
    </Screen>
  );
}

function TagBlackout({
  tag,
  data,
  onSaved,
  onUnauthorized,
}: {
  tag: string;
  data: BlackoutsResponse;
  onSaved: () => void;
  onUnauthorized: () => void;
}) {
  const item = data.blackouts.find((entry) => entry.tag === tag);
  const reached = data.devices[tag] ?? [];
  const { busy, failed, run } = useWrite(onSaved, onUnauthorized);
  const [custom, setCustom] = useState("");
  const [days, setDays] = useState<number[]>(item?.days ?? []);
  const [hours, setHours] = useState({
    starts_at: item?.starts_at || "22:00",
    ends_at: item?.ends_at || "06:00",
  });
  const locked = busy || !data.editable;
  const minutes = Number(custom);
  const customReady = Number.isInteger(minutes) && minutes >= 1 && minutes <= MAX_MINUTES;

  return (
    <>
      {failed && <ErrorNote error={failed} />}

      <Group
        heading={item?.active ? "Running now" : "Start now"}
        footer={
          reached.length > 0 ? `Reaches ${reached.join(", ")}.` : "No device has this tag now."
        }
      >
        <RowBlock className="flex flex-col gap-2">
          <span className="text-sm text-fg">{summarise(item, data.timezone)}</span>
          {item?.active ? (
            <Button variant="primary" disabled={locked} onClick={() => run(() => endBlackout(tag))}>
              End blackout
            </Button>
          ) : (
            <>
              <div className="flex flex-wrap gap-1.5">
                {QUICK.map((choice) => (
                  <Button
                    key={choice.label}
                    variant="danger"
                    disabled={locked}
                    onClick={() => run(() => startBlackout(tag, choice.minutes))}
                  >
                    {choice.label}
                  </Button>
                ))}
              </div>
              <div className="flex items-center gap-1.5">
                <Input
                  type="number"
                  inputMode="numeric"
                  min={1}
                  max={MAX_MINUTES}
                  value={custom}
                  onChange={(event) => setCustom(event.target.value)}
                  placeholder="Minutes"
                  aria-label={`Custom minutes for ${tag}`}
                  className="w-28"
                />
                <Button
                  variant="danger"
                  disabled={locked || !customReady}
                  onClick={() => run(() => startBlackout(tag, minutes))}
                >
                  Start
                </Button>
              </div>
            </>
          )}
        </RowBlock>
      </Group>

      <Group heading="Repeat every week">
        <RowBlock>
          <DayPicker days={days} onChange={setDays} disabled={locked} />
          <FieldHint className="mt-1.5">
            {days.length === 0 ? "Every day." : "Only the days above."}
          </FieldHint>
        </RowBlock>
        <RowBlock>
          <TimeRange
            starts_at={hours.starts_at}
            ends_at={hours.ends_at}
            onChange={(starts_at, ends_at) => setHours({ starts_at, ends_at })}
            timezone={data.timezone}
            disabled={locked}
            hoursOnly
          />
        </RowBlock>
        <RowBlock className="flex flex-wrap gap-1.5">
          <Button
            disabled={locked || hours.starts_at === hours.ends_at}
            onClick={() => run(() => scheduleBlackout(tag, { days, ...hours }))}
          >
            Save schedule
          </Button>
          {item?.scheduled && (
            <Button
              variant="ghost"
              disabled={locked}
              onClick={() =>
                run(() => scheduleBlackout(tag, { days: [], starts_at: "", ends_at: "" }))
              }
            >
              Remove schedule
            </Button>
          )}
        </RowBlock>
      </Group>
    </>
  );
}
