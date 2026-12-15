import {
  ButtonItem, ConfirmModal, Field, Navigation, PanelSection, PanelSectionRow, QuickAccessTab,
  SliderField, ToggleField, showModal, staticClasses,
} from "@decky/ui";
import {
  addEventListener, removeEventListener, callable, definePlugin, toaster,
} from "@decky/api";
import { useEffect, useState } from "react";
import { FaBroom, FaChevronDown, FaChevronUp } from "react-icons/fa";
import { formatSize, loadSteamLanguage, strings } from "./i18n";

type Proc = { pid: number; start_time: number; name: string; state: string; rss_kb: number; cpu: number };
type Session = {
  appid: number; running: boolean; label: string; rss_kb: number; cpu: number; processes: Proc[];
};
type Snapshot = {
  sessions: Session[];
  pressure: { cpu: number | null; memory: number | null; io: number | null };
  memory: { total_kb: number; available_kb: number } | null;
  busy: string[];
};
type Settings = {
  watch_leftovers: boolean; auto_clean: boolean; steam_wait: number; term_grace: number;
};
type Stuck = { pid: number; name: string; state: string };
type Mode = "steam" | "term" | "kill";

const getSnapshot = callable<[], Snapshot>("get_snapshot");
const terminateSession = callable<[appid: number, name: string, mode: Mode], string | null>(
  "terminate_session");
const terminateProcess = callable<
  [pid: number, startTime: number, name: string, force: boolean], string | null>("terminate_process");
const appExited = callable<[appid: number, name: string], void>("app_exited");
const getSettings = callable<[], Settings>("get_settings");
const saveSettings = callable<[settings: Settings], Settings>("save_settings");
const title = "DeckSweep";
const REFRESH_MS = 2000;

// Steam's own app data: display names and the game id that TerminateApp expects.
type Overview = { display_name?: string; m_gameid?: string };
type SteamGlobals = {
  appStore?: { GetAppOverviewByAppID?: (appid: number) => Overview | null };
  SteamClient?: {
    Apps?: { TerminateApp?: (gameId: string, param1: boolean) => void };
    GameSessions?: {
      RegisterForAppLifetimeNotifications?: (
        callback: (notification: { unAppID: number; bRunning: boolean }) => void,
      ) => { unregister: () => void };
    };
  };
};
const steam = () => globalThis as unknown as SteamGlobals;

function overview(appid: number): Overview | null {
  try {
    return steam().appStore?.GetAppOverviewByAppID?.(appid) ?? null;
  } catch {
    return null;
  }
}

function appName(appid: number, fallback: string): string {
  return overview(appid)?.display_name || fallback;
}

// Same as "Exit game": Steam closes the game in its usual way first.
function askSteam(appid: number): boolean {
  const terminate = steam().SteamClient?.Apps?.TerminateApp;
  if (!terminate) return false;
  try {
    terminate(overview(appid)?.m_gameid || String(appid), false);
    return true;
  } catch {
    return false;
  }
}

async function closeSession(session: Session, name: string, force: boolean) {
  let mode: Mode = force ? "kill" : "term";
  if (!force && session.running && askSteam(session.appid)) mode = "steam";
  try {
    await terminateSession(session.appid, name, mode);
  } catch {
    toaster.toast({ title: strings().toast.errorTitle(name), body: strings().actionError, icon: <FaBroom /> });
  }
}

function confirmSession(session: Session, name: string, onStart: () => void) {
  const t = strings().confirm;
  const start = (force: boolean) => { onStart(); void closeSession(session, name, force); };
  showModal(
    <ConfirmModal
      strTitle={t.closeTitle(name)}
      strDescription={session.running ? t.closeBody : strings().confirm.cleanBody}
      strOKButtonText={t.ok}
      strMiddleButtonText={t.force}
      strCancelButtonText={t.cancel}
      onOK={() => start(false)}
      onMiddleButton={() => start(true)}
    />,
  );
}

function confirmProcess(proc: Proc, onStart: () => void) {
  const t = strings().confirm;
  const start = (force: boolean) => {
    onStart();
    terminateProcess(proc.pid, proc.start_time, proc.name, force).catch(() => toaster.toast({
      title: strings().toast.errorTitle(proc.name), body: strings().actionError, icon: <FaBroom />,
    }));
  };
  showModal(
    <ConfirmModal
      strTitle={t.killTitle(proc.name)}
      strDescription={t.killBody}
      strOKButtonText={t.ok}
      strMiddleButtonText={t.force}
      strCancelButtonText={t.cancel}
      onOK={() => start(false)}
      onMiddleButton={() => start(true)}
    />,
  );
}

const percent = (value: number | null) => value === null ? strings().unavailable : `${Math.round(value)}%`;

function SessionRows({ session, busy, onStart }: {
  session: Session; busy: boolean; onStart: (key: string) => void;
}) {
  const t = strings();
  const [open, setOpen] = useState(false);
  const name = appName(session.appid, session.label);
  const stats = `${formatSize(session.rss_kb)} · ${t.cpu} ${percent(session.cpu)} · ${t.processes(session.processes.length)}`;
  return (
    <>
      <PanelSectionRow>
        <ButtonItem
          label={name}
          description={stats}
          disabled={busy}
          onClick={() => confirmSession(session, name, () => onStart(`app:${session.appid}`))}
        >
          {busy ? t.closing : session.running ? t.close : t.clean}
        </ButtonItem>
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem layout="below" onClick={() => setOpen(!open)}>
          <span style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: "8px" }}>
            {t.processes(session.processes.length)}
            {open ? <FaChevronUp /> : <FaChevronDown />}
          </span>
        </ButtonItem>
      </PanelSectionRow>
      {open && session.processes.map((proc) => (
        <PanelSectionRow key={`${proc.pid}:${proc.start_time}`}>
          <ButtonItem
            label={proc.name}
            description={`${formatSize(proc.rss_kb)} · ${t.cpu} ${percent(proc.cpu)} · ${t.states[proc.state] ?? proc.state}`}
            disabled={busy}
            onClick={() => confirmProcess(proc, () => onStart(`pid:${proc.pid}:${proc.start_time}`))}
          >
            {t.kill}
          </ButtonItem>
        </PanelSectionRow>
      ))}
    </>
  );
}

function Content() {
  const t = strings();
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<string[]>([]);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    getSettings().then((data) => { if (active) setSettings(data); }).catch(() => {});
    const refresh = () => getSnapshot()
      .then((data) => {
        if (!active) return;
        setSnapshot(data);
        setError(null);
        // A close the backend no longer reports as busy has finished.
        setPending((keys) => keys.filter((key) => data.busy.includes(key)));
      })
      .catch(() => { if (active) setError(strings().readError); });
    void refresh();
    // Read /proc only while the panel is open.
    const timer = setInterval(refresh, REFRESH_MS);
    return () => { active = false; clearInterval(timer); };
  }, [attempt]);

  const update = (changes: Partial<Settings>) => {
    if (!settings) return;
    const next = { ...settings, ...changes };
    setSettings(next);
    saveSettings(next).then(setSettings).catch(() => {
      setSettings(settings);
      setError(strings().saveError);
    });
  };

  const isBusy = (key: string) => pending.includes(key) || (snapshot?.busy.includes(key) ?? false);
  const onStart = (key: string) => setPending((keys) => [...keys, key]);
  const running = snapshot?.sessions.filter((session) => session.running) ?? [];
  const leftovers = snapshot?.sessions.filter((session) => !session.running) ?? [];
  const memory = snapshot?.memory;
  const pressure = snapshot?.pressure;

  return (
    <>
      {error && (
        <PanelSection>
          <PanelSectionRow>
            <ButtonItem label={error} onClick={() => setAttempt(attempt + 1)}>{t.retry}</ButtonItem>
          </PanelSectionRow>
        </PanelSection>
      )}
      <PanelSection title={t.games}>
        {snapshot && running.length === 0 && (
          <PanelSectionRow><Field label={t.noGames} /></PanelSectionRow>
        )}
        {running.map((session) => (
          <SessionRows key={session.appid} session={session} busy={isBusy(`app:${session.appid}`)}
            onStart={onStart} />
        ))}
      </PanelSection>
      {leftovers.length > 0 && (
        <PanelSection title={t.leftovers}>
          <PanelSectionRow><Field description={t.leftoversHelp} /></PanelSectionRow>
          {leftovers.map((session) => (
            <SessionRows key={session.appid} session={session} busy={isBusy(`app:${session.appid}`)}
              onStart={onStart} />
          ))}
        </PanelSection>
      )}
      <PanelSection title={t.system}>
        <PanelSectionRow>
          <Field label={t.memory}>
            {memory ? `${formatSize(memory.available_kb)} / ${formatSize(memory.total_kb)}` : t.unavailable}
          </Field>
        </PanelSectionRow>
        <PanelSectionRow>
          <Field label={t.pressure} description={t.pressureHelp} childrenLayout="below">
            {pressure
              ? `${t.cpu} ${percent(pressure.cpu)} · ${t.ram} ${percent(pressure.memory)} · ${t.storage} ${percent(pressure.io)}`
              : t.unavailable}
          </Field>
        </PanelSectionRow>
      </PanelSection>
      {settings && (
        <PanelSection title={t.settings}>
          <PanelSectionRow>
            <ToggleField
              label={t.watchLeftovers}
              description={t.watchLeftoversHelp}
              checked={settings.watch_leftovers}
              onChange={(value) => update({ watch_leftovers: value })}
            />
          </PanelSectionRow>
          <PanelSectionRow>
            <ToggleField
              label={t.autoClean}
              description={t.autoCleanHelp}
              checked={settings.auto_clean}
              disabled={!settings.watch_leftovers}
              onChange={(value) => update({ auto_clean: value })}
            />
          </PanelSectionRow>
          <PanelSectionRow>
            <SliderField
              label={t.steamWait}
              description={t.steamWaitHelp}
              value={settings.steam_wait}
              min={0}
              max={20}
              step={1}
              showValue
              valueSuffix=" s"
              onChange={(value) => update({ steam_wait: value })}
            />
          </PanelSectionRow>
          <PanelSectionRow>
            <SliderField
              label={t.termGrace}
              description={t.termGraceHelp}
              value={settings.term_grace}
              min={1}
              max={10}
              step={1}
              showValue
              valueSuffix=" s"
              onChange={(value) => update({ term_grace: value })}
            />
          </PanelSectionRow>
        </PanelSection>
      )}
    </>
  );
}

function resultToast(name: string, closed: number, stuck: Stuck[] | null, auto = false) {
  const t = strings().toast;
  if (stuck === null) return { title: t.errorTitle(name), body: t.errorBody };
  if (stuck.length === 0) {
    return { title: auto ? t.cleanedTitle(name) : t.closedTitle(name), body: t.closedBody(closed) };
  }
  const body = stuck.every((proc) => proc.state === "D") ? t.stuckDisk
    : stuck.every((proc) => proc.state === "Z") ? t.stuckZombie : t.stuckOther;
  return { title: t.stuckTitle(name, stuck.length), body };
}

export default definePlugin(() => {
  void loadSteamLanguage();

  const onResult = (name: string, closed: number, stuck: Stuck[] | null, auto = false) => {
    toaster.toast({ ...resultToast(name, closed, stuck, auto === true), icon: <FaBroom /> });
  };
  const onLeftovers = (_appid: number, name: string, count: number, rssKb: number) => {
    const t = strings().toast;
    toaster.toast({
      title: t.leftoverTitle(name),
      body: t.leftoverBody(count, formatSize(rssKb)),
      icon: <FaBroom />,
      onClick: () => Navigation.OpenQuickAccessMenu(QuickAccessTab.Decky),
    });
  };
  addEventListener("sweep_result", onResult);
  addEventListener("leftovers_found", onLeftovers);

  // When Steam reports a closed game, the backend checks what it left behind.
  let lifetime: { unregister: () => void } | null = null;
  try {
    lifetime = steam().SteamClient?.GameSessions?.RegisterForAppLifetimeNotifications?.((notification) => {
      if (!notification.bRunning && notification.unAppID > 0) {
        appExited(notification.unAppID, appName(notification.unAppID, "")).catch(() => {});
      }
    }) ?? null;
  } catch {
    lifetime = null;
  }

  return {
    name: title,
    titleView: <div className={staticClasses.Title}>{title}</div>,
    content: <Content />,
    icon: <FaBroom />,
    onDismount() {
      removeEventListener("sweep_result", onResult);
      removeEventListener("leftovers_found", onLeftovers);
      lifetime?.unregister();
    },
  };
});
