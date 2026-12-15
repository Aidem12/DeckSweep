// Panel and toast text. The language follows Steam; without a translation, English is used.

export type Strings = {
  games: string;
  noGames: string;
  leftovers: string;
  leftoversHelp: string;
  processes: (count: number) => string;
  close: string;
  clean: string;
  closing: string;
  kill: string;
  states: Record<string, string>;
  system: string;
  memory: string;
  pressure: string;
  pressureHelp: string;
  cpu: string;
  ram: string;
  storage: string;
  unavailable: string;
  settings: string;
  watchLeftovers: string;
  watchLeftoversHelp: string;
  autoClean: string;
  autoCleanHelp: string;
  perfWarnings: string;
  perfWarningsHelp: string;
  background: string;
  backgroundHelp: string;
  internal: string;
  storageTitle: string;
  freeOf: (free: string, total: string) => string;
  lowSpace: string;
  scanLeftovers: string;
  scanning: string;
  noLeftovers: string;
  shaderCache: string;
  protonPrefix: string;
  unknownApp: (appid: number) => string;
  delete: string;
  steamWait: string;
  steamWaitHelp: string;
  termGrace: string;
  termGraceHelp: string;
  readError: string;
  saveError: string;
  actionError: string;
  retry: string;
  confirm: {
    closeTitle: (name: string) => string;
    closeBody: string;
    cleanBody: string;
    killTitle: (name: string) => string;
    killBody: string;
    ok: string;
    force: string;
    cancel: string;
    deleteTitle: (kind: string, name: string) => string;
    deleteShader: (size: string) => string;
    deletePrefix: (size: string) => string;
  };
  toast: {
    closedTitle: (name: string) => string;
    cleanedTitle: (name: string) => string;
    closedBody: (count: number) => string;
    stuckTitle: (name: string, count: number) => string;
    stuckDisk: string;
    stuckZombie: string;
    stuckOther: string;
    errorTitle: (name: string) => string;
    errorBody: string;
    leftoverTitle: (name: string) => string;
    leftoverBody: (count: number, size: string) => string;
    hogTitle: (name: string) => string;
    hogBody: (cpu: number) => string;
    memoryTitle: string;
    memoryBody: (waiting: number) => string;
    diskTitle: (drive: string) => string;
    diskBody: (free: string) => string;
  };
};

const en: Strings = {
  games: "Games",
  noGames: "No games running",
  leftovers: "Leftovers",
  leftoversHelp: "Still running after their game closed",
  processes: (count) => count === 1 ? "1 process" : `${count} processes`,
  close: "Close",
  clean: "Clean",
  closing: "Closing…",
  kill: "End",
  states: {
    R: "running", S: "idle", D: "waiting on storage", T: "stopped", t: "stopped", Z: "ended",
  },
  system: "System",
  memory: "Memory available",
  pressure: "Waiting (last 10 s)",
  pressureHelp: "Time tasks spent waiting for CPU, memory or storage",
  cpu: "CPU",
  ram: "RAM",
  storage: "Storage",
  unavailable: "n/a",
  settings: "Settings",
  watchLeftovers: "Warn about leftovers",
  watchLeftoversHelp: "When a game closes but leaves processes running",
  autoClean: "Clean leftovers automatically",
  autoCleanHelp: "End them without asking; unsaved progress may be lost",
  perfWarnings: "Warnings while playing",
  perfWarningsHelp: "Background CPU use, full memory and almost full storage",
  background: "Background",
  backgroundHelp: "Using CPU outside your games",
  internal: "Internal",
  storageTitle: "Storage",
  freeOf: (free, total) => `${free} free of ${total}`,
  lowSpace: "Almost full: loads and saves may fail",
  scanLeftovers: "Find leftovers of uninstalled games",
  scanning: "Scanning…",
  noLeftovers: "Nothing left behind",
  shaderCache: "Shader cache",
  protonPrefix: "Proton prefix",
  unknownApp: (appid) => `App ${appid}`,
  delete: "Delete",
  steamWait: "Wait for Steam",
  steamWaitHelp: "Seconds Steam gets to close the game before DeckSweep steps in",
  termGrace: "Wait before forcing",
  termGraceHelp: "Seconds between asking processes to close and forcing them",
  readError: "Could not read the processes.",
  saveError: "Could not save the settings.",
  actionError: "Could not start closing it.",
  retry: "Retry",
  confirm: {
    closeTitle: (name) => `Close ${name}?`,
    closeBody: "Steam is asked first. Whatever does not close is ended, and unsaved progress may be lost.",
    cleanBody: "These processes are ended. Unsaved progress may be lost.",
    killTitle: (name) => `End ${name}?`,
    killBody: "Only this process is ended. The game may stop working.",
    ok: "Close",
    force: "Force now",
    cancel: "Cancel",
    deleteTitle: (kind, name) => `Delete ${kind} of ${name}?`,
    deleteShader: (size) => `Frees ${size}. If you reinstall the game, Steam builds it again. This cannot be undone.`,
    deletePrefix: (size) => `Frees ${size}. It may hold saves of games without Steam Cloud; they would be lost. This cannot be undone.`,
  },
  toast: {
    closedTitle: (name) => `${name} closed`,
    cleanedTitle: (name) => `${name}: leftovers cleaned`,
    closedBody: (count) => count === 0 ? "Nothing was left running"
      : count === 1 ? "1 process ended" : `${count} processes ended`,
    stuckTitle: (name, count) => `${name}: ${count} still running`,
    stuckDisk: "Waiting on storage or GPU; a restart frees them",
    stuckZombie: "Already ended; waiting for their parent",
    stuckOther: "They could not be ended",
    errorTitle: (name) => `Could not close ${name}`,
    errorBody: "See the DeckSweep log",
    leftoverTitle: (name) => `${name} left processes`,
    leftoverBody: (count, size) => `${count} running · ${size} · tap to review`,
    hogTitle: (name) => `${name} is using CPU`,
    hogBody: (cpu) => `${cpu}% in the background · tap to review`,
    memoryTitle: "Memory is full",
    memoryBody: (waiting) => `Games may stutter (${waiting}% waiting) · close something`,
    diskTitle: (drive) => `${drive} almost full`,
    diskBody: (free) => `${free} free · loads and saves may fail`,
  },
};

const es: Strings = {
  games: "Juegos",
  noGames: "No hay juegos abiertos",
  leftovers: "Restos",
  leftoversHelp: "Siguen activos tras cerrar su juego",
  processes: (count) => count === 1 ? "1 proceso" : `${count} procesos`,
  close: "Cerrar",
  clean: "Limpiar",
  closing: "Cerrando…",
  kill: "Terminar",
  states: {
    R: "en ejecución", S: "en espera", D: "esperando disco", T: "detenido", t: "detenido", Z: "terminado",
  },
  system: "Sistema",
  memory: "Memoria disponible",
  pressure: "Espera (últimos 10 s)",
  pressureHelp: "Tiempo que las tareas esperaron por CPU, memoria o disco",
  cpu: "CPU",
  ram: "RAM",
  storage: "Disco",
  unavailable: "n/d",
  settings: "Ajustes",
  watchLeftovers: "Avisar de restos",
  watchLeftoversHelp: "Cuando un juego se cierra pero deja procesos activos",
  autoClean: "Limpiar restos automáticamente",
  autoCleanHelp: "Los termina sin preguntar; se puede perder el progreso no guardado",
  perfWarnings: "Avisos durante el juego",
  perfWarningsHelp: "Uso de CPU en segundo plano, memoria llena y poco espacio",
  background: "En segundo plano",
  backgroundHelp: "Usan CPU fuera de tus juegos",
  internal: "Interno",
  storageTitle: "Almacenamiento",
  freeOf: (free, total) => `${free} libres de ${total}`,
  lowSpace: "Casi lleno: cargas y guardados pueden fallar",
  scanLeftovers: "Buscar restos de juegos desinstalados",
  scanning: "Buscando…",
  noLeftovers: "No hay restos",
  shaderCache: "Caché de shaders",
  protonPrefix: "Prefijo de Proton",
  unknownApp: (appid) => `App ${appid}`,
  delete: "Borrar",
  steamWait: "Espera a Steam",
  steamWaitHelp: "Segundos que tiene Steam para cerrar el juego antes de que actúe DeckSweep",
  termGrace: "Espera antes de forzar",
  termGraceHelp: "Segundos entre pedir el cierre a los procesos y forzarlo",
  readError: "No se pudieron leer los procesos.",
  saveError: "No se pudieron guardar los ajustes.",
  actionError: "No se pudo iniciar el cierre.",
  retry: "Reintentar",
  confirm: {
    closeTitle: (name) => `¿Cerrar ${name}?`,
    closeBody: "Primero se le pide a Steam. Lo que no se cierre se termina y se puede perder el progreso no guardado.",
    cleanBody: "Se terminarán estos procesos. Se puede perder el progreso no guardado.",
    killTitle: (name) => `¿Terminar ${name}?`,
    killBody: "Solo se termina este proceso. El juego puede dejar de funcionar.",
    ok: "Cerrar",
    force: "Forzar ya",
    cancel: "Cancelar",
    deleteTitle: (kind, name) => `¿Borrar ${kind} de ${name}?`,
    deleteShader: (size) => `Libera ${size}. Si reinstalas el juego, Steam la vuelve a generar. No se puede deshacer.`,
    deletePrefix: (size) => `Libera ${size}. Puede contener partidas de juegos sin Steam Cloud, que se perderían. No se puede deshacer.`,
  },
  toast: {
    closedTitle: (name) => `${name} cerrado`,
    cleanedTitle: (name) => `${name}: restos limpiados`,
    closedBody: (count) => count === 0 ? "No quedaba nada abierto"
      : count === 1 ? "1 proceso terminado" : `${count} procesos terminados`,
    stuckTitle: (name, count) => `${name}: ${count} siguen activos`,
    stuckDisk: "Esperan al disco o la GPU; se liberan al reiniciar",
    stuckZombie: "Ya terminaron; esperan a su proceso padre",
    stuckOther: "No se pudieron terminar",
    errorTitle: (name) => `No se pudo cerrar ${name}`,
    errorBody: "Revisa el registro de DeckSweep",
    leftoverTitle: (name) => `${name} dejó procesos`,
    leftoverBody: (count, size) => `${count} activos · ${size} · toca para revisar`,
    hogTitle: (name) => `${name} está usando CPU`,
    hogBody: (cpu) => `${cpu}% en segundo plano · toca para revisar`,
    memoryTitle: "Memoria llena",
    memoryBody: (waiting) => `Puede haber tirones (${waiting}% en espera) · cierra algo`,
    diskTitle: (drive) => `${drive} casi lleno`,
    diskBody: (free) => `${free} libres · cargas y guardados pueden fallar`,
  },
};

const translations = { en, es };
export type Locale = keyof typeof translations;

// Steam language names (the console's) → translation.
const steamLanguages: Record<string, Locale> = { english: "en", spanish: "es", latam: "es" };

const has = (object: object, key: string) => Object.prototype.hasOwnProperty.call(object, key);

// Accepts Steam names ("spanish", "latam") and BCP 47 codes ("es-419").
export function localeFrom(value: unknown): Locale | null {
  if (typeof value !== "string" || !value) return null;
  const name = value.toLowerCase();
  if (has(steamLanguages, name)) return steamLanguages[name];
  const base = name.split(/[-_]/)[0];
  return has(translations, base) ? base as Locale : null;
}

let steamLanguage: string | null = null;

// SteamClient.Settings.GetCurrentLanguage() confirms the Steam language
// asynchronously; until then LocalizationManager, already loaded, is used.
export async function loadSteamLanguage() {
  const client = (globalThis as {
    SteamClient?: { Settings?: { GetCurrentLanguage?: () => Promise<string> } };
  }).SteamClient;
  try {
    const language = await client?.Settings?.GetCurrentLanguage?.();
    if (typeof language === "string") steamLanguage = language;
  } catch {
    // Without the Steam API the synchronous detection stays in use.
  }
}

export function currentLocale(): Locale {
  const steamUi = (globalThis as {
    window?: { LocalizationManager?: { m_rgLocalesToUse?: string[] } };
  }).window?.LocalizationManager?.m_rgLocalesToUse?.[0];
  const system = (globalThis as { navigator?: { language?: string } }).navigator?.language;
  return localeFrom(steamLanguage) ?? localeFrom(steamUi) ?? localeFrom(system) ?? "en";
}

export function strings(): Strings {
  return translations[currentLocale()];
}

// "1.2 GB" / "350 MB", with the locale's decimal separator.
export function formatSize(kb: number): string {
  const locale = currentLocale();
  if (kb >= 1024 * 1024) {
    return `${(kb / 1024 / 1024).toLocaleString(locale, { maximumFractionDigits: 1 })} GB`;
  }
  return `${Math.round(kb / 1024).toLocaleString(locale)} MB`;
}
