import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  ArrowDown,
  ArrowUp,
  Crosshair,
  Download,
  Keyboard,
  Play,
  Plus,
  RadioTower,
  RefreshCw,
  Save,
  Square,
  Trash2,
  Upload,
  Usb,
} from "lucide-react";

import { Button } from "./components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "./components/ui/card";
import { Input } from "./components/ui/input";
import { Switch } from "./components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "./components/ui/tabs";

type ButtonKind = "left" | "right" | "middle";
type MouseBackendMode = "software" | "driver" | "hardware";

type Step = {
  id: number;
  x: number;
  y: number;
  button: ButtonKind;
  interval: number;
  hold: number;
  repeats: number;
  jitter: number;
  variance: number;
};

type KeyStep = {
  id: number;
  key: string;
  interval: number;
  hold: number;
  repeats: number;
  variance: number;
};

type VisualAnchor = {
  centerX: number;
  centerY: number;
  x: number;
  y: number;
  width: number;
  height: number;
  pixels: string;
  preview: string;
};

type VisualStep = {
  id: number;
  label: string;
  purpose: string;
  button: ButtonKind;
  interval: number;
  hold: number;
  variance: number;
  searchRadius: number;
  confidence: number;
  anchor: VisualAnchor;
};

type ScreenSnapshot = {
  x: number;
  y: number;
  width: number;
  height: number;
  cursor: { x: number; y: number };
  image: string;
};

type DynamicFrame = {
  t: number;
  width: number;
  height: number;
  image: string;
  cursor: { x: number; y: number };
};

type DynamicStep = {
  id: string;
  eventIndex: number;
  frameIndex: number;
  t: number;
  label: string;
  detail: string;
  purpose: string;
};

type DynamicFlow = {
  id: string;
  name: string;
  createdAt: number;
  events: unknown[];
  frames: DynamicFrame[];
  steps: DynamicStep[];
};

type MouseBackend = {
  mode: MouseBackendMode;
  port: string;
  baud: number;
  resetDelayMs: number;
  connected: boolean;
  transport: string;
  protocolReady: boolean;
  lastResponse: string;
  mouseSignal: string;
  lastError: string;
  driverAvailable?: boolean;
  driverDetail?: string;
};

type Status = {
  state: string;
  message: string;
  clicks: number;
  macroEvents: number;
  recording: boolean;
  dynamicRecording: boolean;
  playingMacro: boolean;
  admin: boolean;
  captureId: number;
  capturedPosition: { x: number; y: number } | null;
  mouseBackend: MouseBackend;
};

type MacroPayload = {
  version: number;
  events: unknown[];
};

type SavedMacro = MacroPayload & {
  id: string;
  name: string;
  createdAt: number;
};

type SerialPortDetail = {
  port: string;
  description: string;
  manufacturer: string;
  hwid: string;
  kind?: string;
  usable?: boolean;
};

type HardwarePortsPayload = {
  ports: string[];
  portDetails?: SerialPortDetail[];
  status: Status;
};

type HardwareDeployPayload = {
  ok: boolean;
  message: string;
  drive?: string;
  drives?: string[];
  status: Status;
};

const MACRO_STORAGE_KEY = "cream-glass-clicker.saved-macros";
const VISUAL_STORAGE_KEY = "cream-glass-clicker.visual-steps";
const DYNAMIC_STORAGE_KEY = "cream-glass-clicker.dynamic-flows";

const buttonLabels: Record<ButtonKind, string> = {
  left: "左键",
  right: "右键",
  middle: "中键",
};

const backendModeOptions: { value: MouseBackendMode; label: string; detail: string }[] = [
  { value: "software", label: "软件", detail: "SendInput" },
  { value: "driver", label: "驱动级", detail: "Interception" },
  { value: "hardware", label: "硬件 HID", detail: "COM 固件" },
];

const defaultStatus: Status = {
  state: "Ready",
  message: "F6 / F8 / F7 / F10 / F11",
  clicks: 0,
  macroEvents: 0,
  recording: false,
  dynamicRecording: false,
  playingMacro: false,
  admin: false,
  captureId: 0,
  capturedPosition: null,
  mouseBackend: {
    mode: "software",
    port: "",
    baud: 115200,
    resetDelayMs: 1200,
    connected: false,
    transport: "win32-file",
    protocolReady: false,
    lastResponse: "",
    mouseSignal: "windows-sendinput",
    lastError: "",
    driverAvailable: false,
    driverDetail: "未检测",
  },
};

async function api<T>(path: string, payload?: unknown): Promise<T> {
  const response = await fetch(path, {
    method: payload === undefined ? "GET" : "POST",
    headers: payload === undefined ? undefined : { "Content-Type": "application/json" },
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });

  if (!response.ok) {
    const text = await response.text();
    let message = text;
    try {
      const payload = JSON.parse(text) as { error?: string; message?: string };
      message = payload.error || payload.message || text;
    } catch {
      // Plain-text errors are expected from older local server builds.
    }
    throw new Error(message || `HTTP ${response.status}`);
  }

  return response.json() as Promise<T>;
}

function errorMessage(error: unknown) {
  const text = error instanceof Error ? error.message : String(error);
  return text.trim() || "操作失败";
}

function readSavedMacros(): SavedMacro[] {
  try {
    const text = window.localStorage.getItem(MACRO_STORAGE_KEY);
    if (!text) return [];
    const payload = JSON.parse(text);
    return Array.isArray(payload) ? payload.filter(isSavedMacro) : [];
  } catch {
    return [];
  }
}

function writeSavedMacros(macros: SavedMacro[]) {
  window.localStorage.setItem(MACRO_STORAGE_KEY, JSON.stringify(macros));
}

function readVisualSteps(): VisualStep[] {
  try {
    const text = window.localStorage.getItem(VISUAL_STORAGE_KEY);
    if (!text) return [];
    const payload = JSON.parse(text);
    return Array.isArray(payload) ? payload.filter(isVisualStep) : [];
  } catch {
    return [];
  }
}

function writeVisualSteps(steps: VisualStep[]) {
  window.localStorage.setItem(VISUAL_STORAGE_KEY, JSON.stringify(steps));
}

function readDynamicFlows(): DynamicFlow[] {
  try {
    const text = window.localStorage.getItem(DYNAMIC_STORAGE_KEY);
    if (!text) return [];
    const payload = JSON.parse(text);
    return Array.isArray(payload) ? payload.filter(isDynamicFlow) : [];
  } catch {
    return [];
  }
}

function writeDynamicFlows(flows: DynamicFlow[]) {
  window.localStorage.setItem(DYNAMIC_STORAGE_KEY, JSON.stringify(flows));
}

function isSavedMacro(value: unknown): value is SavedMacro {
  if (!value || typeof value !== "object") return false;
  const item = value as Partial<SavedMacro>;
  return (
    typeof item.id === "string" &&
    typeof item.name === "string" &&
    typeof item.createdAt === "number" &&
    typeof item.version === "number" &&
    Array.isArray(item.events)
  );
}

function isVisualStep(value: unknown): value is VisualStep {
  if (!value || typeof value !== "object") return false;
  const item = value as Partial<VisualStep>;
  const anchor = item.anchor as Partial<VisualAnchor> | undefined;
  return (
    typeof item.id === "number" &&
    typeof item.label === "string" &&
    typeof item.purpose === "string" &&
    typeof item.interval === "number" &&
    typeof item.hold === "number" &&
    typeof item.variance === "number" &&
    typeof item.searchRadius === "number" &&
    typeof item.confidence === "number" &&
    item.button !== undefined &&
    Boolean(anchor) &&
    typeof anchor?.pixels === "string" &&
    typeof anchor?.preview === "string"
  );
}

function isDynamicFlow(value: unknown): value is DynamicFlow {
  if (!value || typeof value !== "object") return false;
  const item = value as Partial<DynamicFlow>;
  return (
    typeof item.id === "string" &&
    typeof item.name === "string" &&
    typeof item.createdAt === "number" &&
    Array.isArray(item.events) &&
    Array.isArray(item.frames) &&
    Array.isArray(item.steps)
  );
}

function normalizeMacroPayload(value: unknown): MacroPayload {
  if (Array.isArray(value)) {
    return { version: 1, events: value };
  }

  if (!value || typeof value !== "object") {
    throw new Error("宏文件格式不正确");
  }

  const payload = value as Partial<MacroPayload>;
  if (!Array.isArray(payload.events)) {
    throw new Error("宏文件格式不正确");
  }

  return {
    version: typeof payload.version === "number" ? payload.version : 1,
    events: payload.events,
  };
}

function nextMacroName(macros: SavedMacro[]) {
  const usedNumbers = macros
    .map((macro) => /^宏\s+(\d+)$/.exec(macro.name)?.[1])
    .filter((value): value is string => Boolean(value))
    .map((value) => Number(value));
  const nextNumber = usedNumbers.length ? Math.max(...usedNumbers) + 1 : 1;
  return `宏 ${nextNumber}`;
}

function formatMacroTime(value: number) {
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(value);
}

function rhythmLabel(value: string, enabled = true) {
  const parsed = Number(value);
  return enabled && Number.isFinite(parsed) && parsed > 0 ? "随机" : "固定";
}

function parseNumberField(value: string, label: string, minimum = 0) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    throw new Error(`${label} 必须是数字`);
  }
  if (parsed < minimum) {
    throw new Error(`${label} 不能小于 ${minimum}`);
  }
  return Math.round(parsed);
}

function statusText(status: Status) {
  if (status.dynamicRecording) return "动态捕捉中";
  if (status.recording) return "录制中";
  if (status.playingMacro) return "执行中";
  if (status.state === "Run") return "连点中";
  if (status.state === "Rec") return "录制中";
  if (status.state === "Play") return "执行中";
  return "就绪";
}

function footerText(status: Status) {
  if (status.dynamicRecording) return "正在动态捕捉屏幕和操作";
  if (status.recording) return `正在录制，已记录 ${status.macroEvents} 个事件`;
  if (status.playingMacro) return "组合宏正在执行";
  if (status.state === "Run") return `正在连点，已点击 ${status.clicks} 次`;
  return status.admin
    ? "管理员权限 · F6 连点 · F8 录制 · F7 执行 · F10 停止 · F11 取坐标"
    : "普通权限 · 目标窗口权限更高时请用管理员身份启动本工具";
}

function mouseBackendText(status: Status) {
  const backend = status.mouseBackend ?? defaultStatus.mouseBackend;
  if (backend.mode === "driver") {
    return backend.connected ? "驱动级鼠标" : "驱动未启用";
  }
  if (backend.mode === "hardware") {
    return backend.connected ? `硬件 ${backend.port || "COM"}` : "硬件未连接";
  }
  return "软件鼠标";
}

function mouseBackendSubtext(status: Status, selectedMode: MouseBackendMode) {
  const backend = status.mouseBackend ?? defaultStatus.mouseBackend;
  if (selectedMode !== backend.mode) return "待应用";
  if (backend.mode === "driver") {
    if (backend.protocolReady) return "驱动级已启用";
    return backend.driverAvailable ? "驱动待启用" : "驱动未安装";
  }
  if (backend.mode === "hardware") {
    return backend.protocolReady ? `硬件 ${backend.port || "COM"}` : "硬件待验证";
  }
  return "Windows 软件鼠标";
}

function NumberField({
  label,
  value,
  setValue,
  suffix,
  disabled = false,
}: {
  label: string;
  value: string;
  setValue: (value: string) => void;
  suffix?: string;
  disabled?: boolean;
}) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      <span className="input-wrap">
        <Input value={value} onChange={(event) => setValue(event.target.value)} inputMode="numeric" disabled={disabled} />
        {suffix ? <em>{suffix}</em> : null}
      </span>
    </label>
  );
}

function TextField({
  label,
  value,
  setValue,
  disabled = false,
}: {
  label: string;
  value: string;
  setValue: (value: string) => void;
  disabled?: boolean;
}) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      <span className="input-wrap">
        <Input value={value} onChange={(event) => setValue(event.target.value)} disabled={disabled} />
      </span>
    </label>
  );
}

function ButtonPicker({
  value,
  onChange,
}: {
  value: ButtonKind;
  onChange: (value: ButtonKind) => void;
}) {
  return (
    <div className="segmented" role="group" aria-label="鼠标按键">
      {(Object.keys(buttonLabels) as ButtonKind[]).map((item) => (
        <button
          key={item}
          className={value === item ? "segmented-button active" : "segmented-button"}
          onClick={() => onChange(item)}
          type="button"
        >
          {buttonLabels[item]}
        </button>
      ))}
    </div>
  );
}

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card className="panel">
      <CardHeader className="panel-header">
        <CardTitle className="panel-title">{title}</CardTitle>
      </CardHeader>
      <CardContent className="panel-content">{children}</CardContent>
    </Card>
  );
}

export default function App() {
  const [tab, setTab] = useState("quick");
  const [status, setStatus] = useState<Status>(defaultStatus);
  const [errorText, setErrorText] = useState("");

  const [button, setButton] = useState<ButtonKind>("left");
  const [interval, setIntervalMs] = useState("120");
  const [count, setCount] = useState("0");
  const [hold, setHold] = useState("20");
  const [jitter, setJitter] = useState("0");
  const [variance, setVariance] = useState("0");
  const [fixed, setFixed] = useState(false);
  const [x, setX] = useState("0");
  const [y, setY] = useState("0");

  const [stepButton, setStepButton] = useState<ButtonKind>("left");
  const [stepX, setStepX] = useState("0");
  const [stepY, setStepY] = useState("0");
  const [stepInterval, setStepInterval] = useState("150");
  const [stepRepeats, setStepRepeats] = useState("1");
  const [stepHold, setStepHold] = useState("20");
  const [stepJitter, setStepJitter] = useState("0");
  const [stepVariance, setStepVariance] = useState("0");
  const [cycles, setCycles] = useState("1");
  const [steps, setSteps] = useState<Step[]>([]);
  const [selectedStepId, setSelectedStepId] = useState<number | null>(null);

  const [keyName, setKeyName] = useState("Space");
  const [keyInterval, setKeyInterval] = useState("120");
  const [keyCount, setKeyCount] = useState("0");
  const [keyHold, setKeyHold] = useState("20");
  const [keyVariance, setKeyVariance] = useState("0");
  const [keyStepName, setKeyStepName] = useState("Space");
  const [keyStepInterval, setKeyStepInterval] = useState("150");
  const [keyStepRepeats, setKeyStepRepeats] = useState("1");
  const [keyStepHold, setKeyStepHold] = useState("20");
  const [keyStepVariance, setKeyStepVariance] = useState("0");
  const [keyCycles, setKeyCycles] = useState("1");
  const [keySteps, setKeySteps] = useState<KeyStep[]>([]);
  const [selectedKeyStepId, setSelectedKeyStepId] = useState<number | null>(null);

  const [visualLabel, setVisualLabel] = useState("下载按钮");
  const [visualPurpose, setVisualPurpose] = useState("点击页面上的下载入口");
  const [visualButton, setVisualButton] = useState<ButtonKind>("left");
  const [visualInterval, setVisualInterval] = useState("600");
  const [visualHold, setVisualHold] = useState("20");
  const [visualVariance, setVisualVariance] = useState("0");
  const [visualPatchSize, setVisualPatchSize] = useState("44");
  const [visualSearchRadius, setVisualSearchRadius] = useState("240");
  const [visualConfidence, setVisualConfidence] = useState("0.72");
  const [visualCycles, setVisualCycles] = useState("1");
  const [visualBatchMaxItems, setVisualBatchMaxItems] = useState("20");
  const [visualBatchMissingLimit, setVisualBatchMissingLimit] = useState("3");
  const [visualBatchScrollDelta, setVisualBatchScrollDelta] = useState("-5");
  const [visualBatchSettleMs, setVisualBatchSettleMs] = useState("700");
  const [visualBatchScrollAfterItem, setVisualBatchScrollAfterItem] = useState(true);
  const [visualSteps, setVisualSteps] = useState<VisualStep[]>(readVisualSteps);
  const [selectedVisualStepId, setSelectedVisualStepId] = useState<number | null>(null);
  const [screenSnapshot, setScreenSnapshot] = useState<ScreenSnapshot | null>(null);
  const [lastVisualMatch, setLastVisualMatch] = useState("");

  const [dynamicName, setDynamicName] = useState("网页操作流程");
  const [dynamicFrameInterval, setDynamicFrameInterval] = useState("700");
  const [dynamicMaxFrames, setDynamicMaxFrames] = useState("18");
  const [dynamicLoops, setDynamicLoops] = useState("1");
  const [dynamicSpeed, setDynamicSpeed] = useState("1.0");
  const [dynamicStartDelay, setDynamicStartDelay] = useState("2");
  const [dynamicRandom, setDynamicRandom] = useState(false);
  const [dynamicVariance, setDynamicVariance] = useState("0");
  const [dynamicPlayMoves, setDynamicPlayMoves] = useState(true);
  const [dynamicNudge, setDynamicNudge] = useState(false);
  const [dynamicNudgePx, setDynamicNudgePx] = useState("0");
  const [dynamicFrames, setDynamicFrames] = useState<DynamicFrame[]>([]);
  const [dynamicEvents, setDynamicEvents] = useState<unknown[]>([]);
  const [dynamicSteps, setDynamicSteps] = useState<DynamicStep[]>([]);
  const [selectedDynamicStepId, setSelectedDynamicStepId] = useState<string | null>(null);
  const [dynamicFlows, setDynamicFlows] = useState<DynamicFlow[]>(readDynamicFlows);
  const [selectedDynamicFlowId, setSelectedDynamicFlowId] = useState<string | null>(null);
  const [dynamicStepPurpose, setDynamicStepPurpose] = useState("");

  const [macroLoops, setMacroLoops] = useState("1");
  const [macroSpeed, setMacroSpeed] = useState("1.0");
  const [macroStartDelay, setMacroStartDelay] = useState("2");
  const [macroRandom, setMacroRandom] = useState(false);
  const [macroVariance, setMacroVariance] = useState("0");
  const [macroNudge, setMacroNudge] = useState(false);
  const [macroNudgePx, setMacroNudgePx] = useState("0");
  const [playMoves, setPlayMoves] = useState(true);
  const [savedMacros, setSavedMacros] = useState<SavedMacro[]>(readSavedMacros);
  const [selectedMacroId, setSelectedMacroId] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const lastCaptureIdRef = useRef(0);
  const hardwareSyncedRef = useRef(false);

  const [hardwareMode, setHardwareMode] = useState<MouseBackendMode>("software");
  const [hardwarePort, setHardwarePort] = useState("");
  const [hardwareBaud, setHardwareBaud] = useState("115200");
  const [hardwareResetDelay, setHardwareResetDelay] = useState("1200");
  const [hardwarePorts, setHardwarePorts] = useState<string[]>([]);
  const [hardwarePortDetails, setHardwarePortDetails] = useState<SerialPortDetail[]>([]);

  const running = useMemo(
    () => status.state !== "Ready" || status.recording || status.playingMacro,
    [status],
  );
  const selectedStep = useMemo(
    () => steps.find((step) => step.id === selectedStepId) ?? null,
    [selectedStepId, steps],
  );
  const selectedKeyStep = useMemo(
    () => keySteps.find((step) => step.id === selectedKeyStepId) ?? null,
    [keySteps, selectedKeyStepId],
  );
  const selectedVisualStep = useMemo(
    () => visualSteps.find((step) => step.id === selectedVisualStepId) ?? null,
    [selectedVisualStepId, visualSteps],
  );
  const selectedDynamicStep = useMemo(
    () => dynamicSteps.find((step) => step.id === selectedDynamicStepId) ?? null,
    [dynamicSteps, selectedDynamicStepId],
  );

  function applyCapturedPosition(nextStatus: Status) {
    const captureId = nextStatus.captureId ?? 0;
    if (captureId > lastCaptureIdRef.current && nextStatus.capturedPosition) {
      lastCaptureIdRef.current = captureId;
      setX(String(nextStatus.capturedPosition.x));
      setY(String(nextStatus.capturedPosition.y));
      setStepX(String(nextStatus.capturedPosition.x));
      setStepY(String(nextStatus.capturedPosition.y));
      setFixed(true);
    }
  }

  function syncHardwareControls(nextStatus: Status, force = false) {
    if (hardwareSyncedRef.current && !force) return;
    const backend = nextStatus.mouseBackend ?? defaultStatus.mouseBackend;
    setHardwareMode(backend.mode ?? "software");
    setHardwarePort(backend.port || "");
    setHardwareBaud(String(backend.baud || 115200));
    setHardwareResetDelay(String(backend.resetDelayMs ?? 1200));
    hardwareSyncedRef.current = true;
  }

  useEffect(() => {
    const refreshStatus = () => {
      api<Status>("/api/status")
        .then((nextStatus) => {
          setStatus(nextStatus);
          applyCapturedPosition(nextStatus);
          syncHardwareControls(nextStatus);
        })
        .catch(() => undefined);
    };
    refreshStatus();
    void refreshHardwarePorts();
    const timer = window.setInterval(refreshStatus, 500);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    const stopOnUnload = () => {
      const body = "{}";
      try {
        if ("sendBeacon" in navigator) {
          navigator.sendBeacon("/api/stop", new Blob([body], { type: "application/json" }));
          return;
        }
      } catch {
        // Fall back to fetch below.
      }
      try {
        void fetch("/api/stop", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body,
          keepalive: true,
        });
      } catch {
        // The page is unloading; there is nothing useful to show.
      }
    };
    window.addEventListener("pagehide", stopOnUnload);
    window.addEventListener("beforeunload", stopOnUnload);
    return () => {
      window.removeEventListener("pagehide", stopOnUnload);
      window.removeEventListener("beforeunload", stopOnUnload);
    };
  }, []);

  useEffect(() => {
    writeVisualSteps(visualSteps);
  }, [visualSteps]);

  useEffect(() => {
    writeDynamicFlows(dynamicFlows);
  }, [dynamicFlows]);

  async function runAction(action: () => Promise<unknown>) {
    try {
      setErrorText("");
      await action();
      const nextStatus = await api<Status>("/api/status");
      setStatus(nextStatus);
      applyCapturedPosition(nextStatus);
      syncHardwareControls(nextStatus);
    } catch (error) {
      setErrorText(errorMessage(error));
    }
  }

  async function refreshHardwarePorts() {
    const payload = await api<HardwarePortsPayload>("/api/hardware/ports");
    setHardwarePorts(payload.ports);
    setHardwarePortDetails(
      payload.portDetails ??
        payload.ports.map((port) => ({ port, description: "", manufacturer: "", hwid: "", kind: "serial", usable: true })),
    );
    setStatus(payload.status);
    applyCapturedPosition(payload.status);
    syncHardwareControls(payload.status);
  }

  async function configureHardwareMouse(nextMode: MouseBackendMode = hardwareMode, nextPort = hardwarePort) {
    if (nextMode === "hardware") {
      const warning = unsupportedHardwarePortMessage(nextPort);
      if (warning) throw new Error(warning);
    }
    try {
      const nextStatus = await api<Status>("/api/hardware/configure", {
        mode: nextMode,
        port: nextPort.trim(),
        baud: hardwareBaud,
        resetDelayMs: hardwareResetDelay,
      });
      setStatus(nextStatus);
      applyCapturedPosition(nextStatus);
      syncHardwareControls(nextStatus, true);
    } catch (error) {
      const nextStatus = await api<Status>("/api/status");
      setStatus(nextStatus);
      applyCapturedPosition(nextStatus);
      syncHardwareControls(nextStatus, true);
      throw error;
    }
  }

  async function testHardwareMouse() {
    await api("/api/hardware/test", {});
  }

  async function deployHardwareFirmware() {
    const payload = await api<HardwareDeployPayload>("/api/hardware/deploy-pico", {});
    setErrorText(payload.message);
    setStatus(payload.status);
    applyCapturedPosition(payload.status);
    syncHardwareControls(payload.status, true);
    await refreshHardwarePorts();
  }

  function selectHardwarePort(port: string) {
    setHardwarePort(port);
    const warning = unsupportedHardwarePortMessage(port);
    if (warning) {
      setErrorText(warning);
      return;
    }
    if (hardwareMode === "hardware") {
      void runAction(() => configureHardwareMouse("hardware", port));
    }
  }

  function hardwarePortDetail(port: string) {
    return hardwarePortDetails.find((item) => item.port === port) ?? null;
  }

  function unsupportedHardwarePortMessage(port: string) {
    const detail = hardwarePortDetail(port);
    if (!detail || detail.usable !== false) return "";
    if (detail.kind === "bluetooth") {
      return `${port} 是蓝牙串口，不是 USB HID 硬件鼠标端口；请插入已烧录固件的 Arduino Leonardo/Pro Micro/Pico 后刷新端口`;
    }
    return `${port} 不是可用的 USB HID 硬件鼠标端口`;
  }

  function changeHardwareMode(nextMode: MouseBackendMode) {
    setHardwareMode(nextMode);
    if (nextMode === "hardware" && !hardwarePort.trim()) {
      setErrorText("请先选择或填写 COM 端口");
      return;
    }
    void runAction(() => configureHardwareMouse(nextMode));
  }

  async function capturePosition() {
    const pos = await api<{ x: number; y: number }>("/api/position");
    setX(String(pos.x));
    setY(String(pos.y));
    setStepX(String(pos.x));
    setStepY(String(pos.y));
    setFixed(true);
  }

  async function startQuick() {
    await api("/api/click/start", {
      mode: "single",
      button,
      interval,
      count,
      hold,
      jitter,
      variance,
      fixed,
      x,
      y,
    });
  }

  async function stopAll() {
    await api("/api/stop", {});
  }

  async function captureStepPosition() {
    const pos = await api<{ x: number; y: number }>("/api/position");
    setStepX(String(pos.x));
    setStepY(String(pos.y));
    setSelectedStepId(null);
  }

  function readStepDraft() {
    return {
      x: parseNumberField(stepX, "X 坐标", -100000),
      y: parseNumberField(stepY, "Y 坐标", -100000),
      button: stepButton,
      interval: parseNumberField(stepInterval, "间隔", 1),
      hold: parseNumberField(stepHold, "按住", 0),
      repeats: parseNumberField(stepRepeats, "重复", 1),
      jitter: parseNumberField(stepJitter, "抖动", 0),
      variance: parseNumberField(stepVariance, "间隔浮动", 0),
    };
  }

  async function saveDraftStep() {
    const draft = readStepDraft();
    const nextId = Date.now();
    setSteps((current) => {
      if (selectedStepId !== null && current.some((step) => step.id === selectedStepId)) {
        return current.map((step) => (step.id === selectedStepId ? { ...step, ...draft } : step));
      }
      return [...current, { id: nextId, ...draft }];
    });
    if (selectedStepId === null) {
      setSelectedStepId(nextId);
    }
  }

  function selectStep(step: Step) {
    setSelectedStepId(step.id);
    setStepX(String(step.x));
    setStepY(String(step.y));
    setStepButton(step.button);
    setStepInterval(String(step.interval));
    setStepHold(String(step.hold));
    setStepRepeats(String(step.repeats));
    setStepJitter(String(step.jitter));
    setStepVariance(String(step.variance));
  }

  function moveStep(id: number, direction: -1 | 1) {
    setSteps((current) => {
      const index = current.findIndex((step) => step.id === id);
      const targetIndex = index + direction;
      if (index < 0 || targetIndex < 0 || targetIndex >= current.length) {
        return current;
      }
      const next = [...current];
      [next[index], next[targetIndex]] = [next[targetIndex], next[index]];
      return next;
    });
  }

  function deleteStep(id: number) {
    setSteps((current) => current.filter((step) => step.id !== id));
    if (selectedStepId === id) {
      setSelectedStepId(null);
    }
  }

  function clearSteps() {
    setSteps([]);
    setSelectedStepId(null);
  }

  async function startSequence() {
    await api("/api/click/start", {
      mode: "sequence",
      cycles,
      steps,
    });
  }

  function readKeyStepDraft() {
    const key = keyStepName.trim();
    if (!key) {
      throw new Error("按键不能为空");
    }
    return {
      key,
      interval: parseNumberField(keyStepInterval, "间隔", 1),
      hold: parseNumberField(keyStepHold, "按住", 0),
      repeats: parseNumberField(keyStepRepeats, "重复", 1),
      variance: parseNumberField(keyStepVariance, "间隔浮动", 0),
    };
  }

  async function startKeySingle() {
    const key = keyName.trim();
    if (!key) {
      throw new Error("按键不能为空");
    }
    await api("/api/click/start", {
      mode: "key_single",
      key,
      interval: keyInterval,
      count: keyCount,
      hold: keyHold,
      variance: keyVariance,
    });
  }

  async function saveKeyDraftStep() {
    const draft = readKeyStepDraft();
    const nextId = Date.now();
    setKeySteps((current) => {
      if (selectedKeyStepId !== null && current.some((step) => step.id === selectedKeyStepId)) {
        return current.map((step) => (step.id === selectedKeyStepId ? { ...step, ...draft } : step));
      }
      return [...current, { id: nextId, ...draft }];
    });
    if (selectedKeyStepId === null) {
      setSelectedKeyStepId(nextId);
    }
  }

  function selectKeyStep(step: KeyStep) {
    setSelectedKeyStepId(step.id);
    setKeyStepName(step.key);
    setKeyStepInterval(String(step.interval));
    setKeyStepHold(String(step.hold));
    setKeyStepRepeats(String(step.repeats));
    setKeyStepVariance(String(step.variance));
  }

  function moveKeyStep(id: number, direction: -1 | 1) {
    setKeySteps((current) => {
      const index = current.findIndex((step) => step.id === id);
      const targetIndex = index + direction;
      if (index < 0 || targetIndex < 0 || targetIndex >= current.length) {
        return current;
      }
      const next = [...current];
      [next[index], next[targetIndex]] = [next[targetIndex], next[index]];
      return next;
    });
  }

  function deleteKeyStep(id: number) {
    setKeySteps((current) => current.filter((step) => step.id !== id));
    if (selectedKeyStepId === id) {
      setSelectedKeyStepId(null);
    }
  }

  function clearKeySteps() {
    setKeySteps([]);
    setSelectedKeyStepId(null);
  }

  async function startKeySequence() {
    await api("/api/click/start", {
      mode: "key_sequence",
      cycles: keyCycles,
      steps: keySteps,
    });
  }

  function readVisualDraft(anchor: VisualAnchor) {
    const label = visualLabel.trim() || "视觉步骤";
    return {
      label,
      purpose: visualPurpose.trim(),
      button: visualButton,
      interval: parseNumberField(visualInterval, "间隔", 1),
      hold: parseNumberField(visualHold, "按住", 0),
      variance: parseNumberField(visualVariance, "间隔浮动", 0),
      searchRadius: parseNumberField(visualSearchRadius, "搜索范围", 20),
      confidence: Number(visualConfidence) || 0.72,
      anchor,
    };
  }

  async function refreshScreenSnapshot() {
    const snapshot = await api<ScreenSnapshot>("/api/vision/snapshot");
    setScreenSnapshot(snapshot);
  }

  async function captureVisualStep() {
    const patchSize = parseNumberField(visualPatchSize, "捕捉尺寸", 12);
    const payload = await api<{ anchor: VisualAnchor }>("/api/vision/capture-anchor", { patchSize });
    const draft = readVisualDraft(payload.anchor);
    const nextId = Date.now();
    setVisualSteps((current) => {
      if (selectedVisualStepId !== null && current.some((step) => step.id === selectedVisualStepId)) {
        return current.map((step) => (step.id === selectedVisualStepId ? { ...step, ...draft } : step));
      }
      return [...current, { id: nextId, ...draft }];
    });
    if (selectedVisualStepId === null) {
      setSelectedVisualStepId(nextId);
    }
  }

  async function updateVisualStep() {
    if (!selectedVisualStep) {
      throw new Error("没有选中的视觉步骤");
    }
    const draft = readVisualDraft(selectedVisualStep.anchor);
    setVisualSteps((current) =>
      current.map((step) => (step.id === selectedVisualStep.id ? { ...step, ...draft } : step)),
    );
  }

  function selectVisualStep(step: VisualStep) {
    setSelectedVisualStepId(step.id);
    setVisualLabel(step.label);
    setVisualPurpose(step.purpose);
    setVisualButton(step.button);
    setVisualInterval(String(step.interval));
    setVisualHold(String(step.hold));
    setVisualVariance(String(step.variance));
    setVisualSearchRadius(String(step.searchRadius));
    setVisualConfidence(String(step.confidence));
  }

  function moveVisualStep(id: number, direction: -1 | 1) {
    setVisualSteps((current) => {
      const index = current.findIndex((step) => step.id === id);
      const targetIndex = index + direction;
      if (index < 0 || targetIndex < 0 || targetIndex >= current.length) {
        return current;
      }
      const next = [...current];
      [next[index], next[targetIndex]] = [next[targetIndex], next[index]];
      return next;
    });
  }

  function deleteVisualStep(id: number) {
    setVisualSteps((current) => current.filter((step) => step.id !== id));
    if (selectedVisualStepId === id) {
      setSelectedVisualStepId(null);
    }
  }

  function clearVisualSteps() {
    setVisualSteps([]);
    setSelectedVisualStepId(null);
    setLastVisualMatch("");
  }

  async function testVisualStep() {
    if (!selectedVisualStep) {
      throw new Error("没有选中的视觉步骤");
    }
    const payload = await api<{ match: { found: boolean; confidence: number; x: number; y: number } }>(
      "/api/vision/test",
      {
        anchor: selectedVisualStep.anchor,
        searchRadius: visualSearchRadius,
        confidence: visualConfidence,
      },
    );
    setLastVisualMatch(
      `${payload.match.found ? "已找到" : "未达到阈值"} · ${payload.match.confidence} · ${payload.match.x}, ${payload.match.y}`,
    );
  }

  async function playVisualWorkflow() {
    await api("/api/vision/play", {
      cycles: visualCycles,
      steps: visualSteps,
    });
  }

  async function playVisualBatch() {
    if (visualSteps.length === 0) {
      throw new Error("请先捕捉目标锚点");
    }
    await api("/api/vision/batch-play", {
      steps: visualSteps,
      maxItems: visualBatchMaxItems,
      missingLimit: visualBatchMissingLimit,
      scrollDelta: visualBatchScrollDelta,
      settleMs: visualBatchSettleMs,
      scrollAfterItem: visualBatchScrollAfterItem,
    });
  }

  async function startDynamicCapture() {
    await api("/api/dynamic/start", {
      frameInterval: dynamicFrameInterval,
      maxFrames: dynamicMaxFrames,
      previewWidth: 320,
    });
    setDynamicFrames([]);
    setDynamicEvents([]);
    setDynamicSteps([]);
    setSelectedDynamicStepId(null);
    setSelectedDynamicFlowId(null);
  }

  async function stopDynamicCapture() {
    const payload = await api<{ events: unknown[]; frames: DynamicFrame[]; steps: DynamicStep[] }>(
      "/api/dynamic/stop",
      {},
    );
    setDynamicEvents(payload.events);
    setDynamicFrames(payload.frames);
    setDynamicSteps(payload.steps);
    const firstStep = payload.steps[0];
    setSelectedDynamicStepId(firstStep?.id ?? null);
    setDynamicStepPurpose(firstStep?.purpose ?? "");
  }

  function selectDynamicStep(step: DynamicStep) {
    setSelectedDynamicStepId(step.id);
    setDynamicStepPurpose(step.purpose);
  }

  function updateDynamicStepPurpose() {
    if (!selectedDynamicStep) {
      throw new Error("没有选中的动态步骤");
    }
    setDynamicSteps((current) =>
      current.map((step) => (step.id === selectedDynamicStep.id ? { ...step, purpose: dynamicStepPurpose } : step)),
    );
  }

  function confirmDynamicFlow() {
    if (dynamicEvents.length === 0 || dynamicSteps.length === 0) {
      throw new Error("没有可确认的动态流程");
    }
    const id = `dynamic-${Date.now()}`;
    const flow: DynamicFlow = {
      id,
      name: dynamicName.trim() || `动态流程 ${dynamicFlows.length + 1}`,
      createdAt: Date.now(),
      events: dynamicEvents,
      frames: dynamicFrames,
      steps: dynamicSteps,
    };
    const next = [flow, ...dynamicFlows];
    setDynamicFlows(next);
    setSelectedDynamicFlowId(id);
  }

  function loadDynamicFlow(flow: DynamicFlow) {
    setSelectedDynamicFlowId(flow.id);
    setDynamicName(flow.name);
    setDynamicEvents(flow.events);
    setDynamicFrames(flow.frames);
    setDynamicSteps(flow.steps);
    const firstStep = flow.steps[0];
    setSelectedDynamicStepId(firstStep?.id ?? null);
    setDynamicStepPurpose(firstStep?.purpose ?? "");
  }

  function deleteDynamicFlow(id: string) {
    const next = dynamicFlows.filter((flow) => flow.id !== id);
    setDynamicFlows(next);
    if (selectedDynamicFlowId === id) {
      setSelectedDynamicFlowId(null);
    }
  }

  async function playDynamicFlow(flow?: DynamicFlow, loopsOverride?: string) {
    const target = flow ?? {
      events: dynamicEvents,
      frames: dynamicFrames,
      steps: dynamicSteps,
    };
    await api("/api/dynamic/play", {
      events: target.events,
      loops: loopsOverride ?? dynamicLoops,
      speed: dynamicSpeed,
      startDelay: dynamicStartDelay,
      playMoves: dynamicPlayMoves,
      variance: dynamicRandom ? dynamicVariance : "0",
      nudge: dynamicNudge,
      nudgePx: dynamicNudgePx,
    });
  }

  async function toggleRecord() {
    await api(status.recording ? "/api/macro/stop-record" : "/api/macro/start-record", {});
  }

  async function playMacro(loopsOverride?: string) {
    await api("/api/macro/play", {
      loops: loopsOverride ?? macroLoops,
      speed: macroSpeed,
      startDelay: macroStartDelay,
      playMoves,
      variance: macroRandom ? macroVariance : "0",
      nudge: macroNudge,
      nudgePx: macroNudgePx,
    });
  }

  async function clearCurrentMacro() {
    await api("/api/macro/clear", {});
    setSelectedMacroId(null);
  }

  async function saveMacro() {
    const payload = await api<MacroPayload>("/api/macro/export");
    const macroPayload = normalizeMacroPayload(payload);
    if (macroPayload.events.length === 0) {
      throw new Error("没有可保存的宏");
    }

    const id = `macro-${Date.now()}`;
    const saved: SavedMacro = {
      ...macroPayload,
      id,
      name: nextMacroName(savedMacros),
      createdAt: Date.now(),
    };
    const nextMacros = [saved, ...savedMacros];
    writeSavedMacros(nextMacros);
    setSavedMacros(nextMacros);
    setSelectedMacroId(id);
  }

  async function loadSavedMacro(macro: SavedMacro) {
    await api("/api/macro/load", { version: macro.version, events: macro.events });
    setSelectedMacroId(macro.id);
  }

  async function startSavedMacro(macro: SavedMacro, loopsOverride?: string) {
    await api("/api/macro/load", { version: macro.version, events: macro.events });
    setSelectedMacroId(macro.id);
    await playMacro(loopsOverride);
  }

  async function deleteSavedMacro(id: string) {
    const nextMacros = savedMacros.filter((macro) => macro.id !== id);
    writeSavedMacros(nextMacros);
    setSavedMacros(nextMacros);
    if (selectedMacroId === id) {
      setSelectedMacroId(null);
    }
  }

  async function loadMacro(file: File) {
    const text = await file.text();
    const payload = normalizeMacroPayload(JSON.parse(text));
    await api("/api/macro/load", payload);

    const id = `macro-${Date.now()}`;
    const saved: SavedMacro = {
      ...payload,
      id,
      name: nextMacroName(savedMacros),
      createdAt: Date.now(),
    };
    const nextMacros = [saved, ...savedMacros];
    writeSavedMacros(nextMacros);
    setSavedMacros(nextMacros);
    setSelectedMacroId(id);
    if (fileRef.current) {
      fileRef.current.value = "";
    }
  }

  return (
    <main className="app-root">
      <Tabs value={tab} onValueChange={setTab} className="app-frame">
        <aside className="sidebar">
          <div className="brand">
            <div className="brand-mark">
              <Usb />
            </div>
            <div>
              <h1>HID Click Studio</h1>
              <p>USB Automation Console</p>
            </div>
          </div>

          <div className={running ? "run-card active" : "run-card"}>
            <span>{statusText(status)}</span>
            <strong>{status.clicks}</strong>
            <em>点击次数</em>
          </div>

          <TabsList className="nav-list">
            <TabsTrigger value="quick" className="nav-button">
              <span>快速连点</span>
            </TabsTrigger>
            <TabsTrigger value="multi" className="nav-button">
              <span>连续多点</span>
            </TabsTrigger>
            <TabsTrigger value="keys" className="nav-button">
              <span>按键连发</span>
            </TabsTrigger>
            <TabsTrigger value="vision" className="nav-button">
              <span>视觉捕捉</span>
            </TabsTrigger>
            <TabsTrigger value="macro" className="nav-button">
              <span>组合宏</span>
            </TabsTrigger>
          </TabsList>

          <div className="hotkey-box">
            <span>快捷键</span>
            <p>F6 连点</p>
            <p>F8 录制 · F7 执行</p>
            <p>F10 停止 · F11 取坐标</p>
          </div>
        </aside>

        <section className="main-panel">
          <header className="content-head">
            <div>
              <span className="section-kicker">
                {tab === "quick"
                  ? "Quick"
                  : tab === "multi"
                    ? "Queue"
                    : tab === "keys"
                      ? "Keys"
                      : tab === "vision"
                        ? "Vision"
                        : "Macro"}
              </span>
              <h2>
                {tab === "quick"
                  ? "快速连点"
                  : tab === "multi"
                    ? "连续多点"
                    : tab === "keys"
                      ? "按键连发"
                      : tab === "vision"
                        ? "视觉捕捉"
                        : "组合宏"}
              </h2>
            </div>
            <div className="status-strip">
              <div>
                <span>状态</span>
                <strong>{statusText(status)}</strong>
              </div>
              <div>
                <span>宏事件</span>
                <strong>{status.macroEvents}</strong>
              </div>
              <div>
                <span>鼠标输出</span>
                <strong>{mouseBackendText(status)}</strong>
              </div>
            </div>
          </header>

          <section className="global-hardware-panel" aria-label="全局鼠标输出">
            <div className="global-hardware-mode">
              <span className="global-hardware-icon">
                <Usb />
              </span>
              <span>
                <strong>全局鼠标输出</strong>
                <em>{mouseBackendSubtext(status, hardwareMode)}</em>
              </span>
              <div className="backend-mode-tabs" role="group" aria-label="鼠标输出模式">
                {backendModeOptions.map((item) => (
                  <button
                    key={item.value}
                    className={hardwareMode === item.value ? "backend-mode-option active" : "backend-mode-option"}
                    disabled={running}
                    onClick={() => changeHardwareMode(item.value)}
                    type="button"
                  >
                    <span>{item.label}</span>
                    <small>{item.detail}</small>
                  </button>
                ))}
              </div>
            </div>

            <div className="global-hardware-controls">
              <TextField label="COM 端口" value={hardwarePort} setValue={setHardwarePort} disabled={hardwareMode !== "hardware"} />
              <NumberField label="波特率" value={hardwareBaud} setValue={setHardwareBaud} disabled={hardwareMode !== "hardware"} />
              <NumberField
                label="复位等待"
                value={hardwareResetDelay}
                setValue={setHardwareResetDelay}
                suffix="ms"
                disabled={hardwareMode !== "hardware"}
              />
            </div>

            <div className="global-hardware-actions">
              <Button className="tool-button neutral" onClick={() => runAction(refreshHardwarePorts)}>
                <RefreshCw />
                刷新
              </Button>
              <Button
                className="tool-button neutral"
                disabled={running || hardwareMode !== "hardware"}
                onClick={() => runAction(deployHardwareFirmware)}
              >
                <Upload />
                部署
              </Button>
              <Button
                className="tool-button primary"
                disabled={running || (hardwareMode === "hardware" && Boolean(unsupportedHardwarePortMessage(hardwarePort)))}
                onClick={() => runAction(configureHardwareMouse)}
              >
                <Usb />
                应用
              </Button>
              <Button
                className="tool-button neutral"
                disabled={status.mouseBackend.mode === "software" || !status.mouseBackend.connected}
                onClick={() => runAction(testHardwareMouse)}
              >
                <RadioTower />
                测试
              </Button>
            </div>

            <div className="global-hardware-status">
              <div>
                <span>连接</span>
                <strong>
                  {status.mouseBackend.mode === "software" ? "软件" : status.mouseBackend.connected ? "已连接" : "未连接"}
                </strong>
              </div>
              <div>
                <span>{status.mouseBackend.mode === "hardware" ? "固件" : status.mouseBackend.mode === "driver" ? "驱动" : "接口"}</span>
                <strong>
                  {status.mouseBackend.mode === "driver"
                    ? status.mouseBackend.protocolReady
                      ? "已加载"
                      : status.mouseBackend.driverAvailable
                        ? "待启用"
                        : "未安装"
                    : status.mouseBackend.protocolReady
                      ? "已握手"
                      : status.mouseBackend.mode === "hardware"
                        ? "待验证"
                        : "SendInput"}
                </strong>
              </div>
              <div>
                <span>通道</span>
                <strong>{status.mouseBackend.transport || "closed"}</strong>
              </div>
              <div>
                <span>错误</span>
                <strong>{status.mouseBackend.lastError || "无"}</strong>
              </div>
              <div>
                <span>详情</span>
                <strong>
                  {status.mouseBackend.mode === "driver"
                    ? status.mouseBackend.driverDetail || status.mouseBackend.lastResponse || "无"
                    : status.mouseBackend.lastResponse || "无"}
                </strong>
              </div>
            </div>

            <div className="global-port-list">
              {hardwarePorts.length === 0 ? (
                <span className="port-empty">未发现串口</span>
              ) : (
                hardwarePorts.map((port) => {
                  const detail = hardwarePortDetail(port);
                  return (
                    <button
                      className={[
                        "port-chip",
                        hardwarePort === port ? "active" : "",
                        detail?.usable === false ? "unusable" : "",
                      ]
                        .filter(Boolean)
                        .join(" ")}
                      key={port}
                      onClick={() => selectHardwarePort(port)}
                      type="button"
                    >
                      <span>{port}</span>
                      {detail?.description ? <em>{detail.description}</em> : null}
                      {detail?.usable === false ? <small>不可用作 HID 鼠标</small> : null}
                    </button>
                  );
                })
              )}
            </div>
          </section>

          {errorText ? <div className="error-banner">{errorText}</div> : null}

          <TabsContent value="quick" className="page">
            <div className="layout two-columns">
              <Panel title={`点击参数 · ${rhythmLabel(variance)}`}>
                <div className="form-stack">
                  <div className="field">
                    <span className="field-label">鼠标按键</span>
                    <ButtonPicker value={button} onChange={setButton} />
                  </div>
                  <div className="form-grid">
                    <NumberField label="间隔" value={interval} setValue={setIntervalMs} suffix="ms" />
                    <NumberField label="次数" value={count} setValue={setCount} />
                    <NumberField label="按住" value={hold} setValue={setHold} suffix="ms" />
                    <NumberField label="抖动" value={jitter} setValue={setJitter} suffix="px" />
                    <NumberField label="浮动" value={variance} setValue={setVariance} suffix="ms" />
                  </div>
                </div>
              </Panel>

              <Panel title="目标与控制">
                <div className="form-stack">
                  <label className="switch-row">
                    <span>
                      <strong>固定点击位置</strong>
                      <em>{fixed ? "点击后释放鼠标" : "跟随当前鼠标位置"}</em>
                    </span>
                    <Switch checked={fixed} onCheckedChange={setFixed} className="toggle" />
                  </label>
                  <div className="form-grid">
                    <NumberField label="X 坐标" value={x} setValue={setX} />
                    <NumberField label="Y 坐标" value={y} setValue={setY} />
                  </div>
                  <div className="button-grid">
                    <Button className="tool-button neutral" onClick={() => runAction(capturePosition)}>
                      <Crosshair />
                      F11 取坐标
                    </Button>
                    <Button className="tool-button primary" disabled={running} onClick={() => runAction(startQuick)}>
                      <Play />
                      开始
                    </Button>
                    <Button className="tool-button danger" disabled={!running} onClick={() => runAction(stopAll)}>
                      <Square />
                      停止
                    </Button>
                  </div>
                </div>
              </Panel>

            </div>
          </TabsContent>

          <TabsContent value="multi" className="page">
            <div className="layout two-columns">
              <Panel
                title={
                  selectedStep
                    ? `编辑第 ${steps.findIndex((step) => step.id === selectedStep.id) + 1} 点 · ${rhythmLabel(stepVariance)}`
                    : `新增点位 · ${rhythmLabel(stepVariance)}`
                }
              >
                <div className="form-stack">
                  <div className="form-grid">
                    <NumberField label="X 坐标" value={stepX} setValue={setStepX} />
                    <NumberField label="Y 坐标" value={stepY} setValue={setStepY} />
                  </div>
                  <div className="field">
                    <span className="field-label">鼠标按键</span>
                    <ButtonPicker value={stepButton} onChange={setStepButton} />
                  </div>
                  <div className="form-grid">
                    <NumberField label="间隔" value={stepInterval} setValue={setStepInterval} suffix="ms" />
                    <NumberField label="重复" value={stepRepeats} setValue={setStepRepeats} />
                    <NumberField label="按住" value={stepHold} setValue={setStepHold} suffix="ms" />
                    <NumberField label="抖动" value={stepJitter} setValue={setStepJitter} suffix="px" />
                    <NumberField label="浮动" value={stepVariance} setValue={setStepVariance} suffix="ms" />
                    <NumberField label="循环" value={cycles} setValue={setCycles} />
                  </div>
                  <div className="point-actions">
                    <Button className="tool-button neutral" onClick={() => runAction(captureStepPosition)}>
                      <Crosshair />
                      F11 取坐标
                    </Button>
                    <Button className="tool-button neutral" onClick={() => runAction(saveDraftStep)}>
                      {selectedStep ? <Save /> : <Plus />}
                      {selectedStep ? "更新点位" : `加入第 ${steps.length + 1} 点`}
                    </Button>
                    <Button
                      className="tool-button primary"
                      disabled={running || steps.length === 0}
                      onClick={() => runAction(startSequence)}
                    >
                      <Play />
                      运行队列
                    </Button>
                    <Button className="tool-button danger" disabled={!running} onClick={() => runAction(stopAll)}>
                      <Square />
                      停止
                    </Button>
                  </div>
                </div>
              </Panel>

              <Panel title="点位排列">
                <div className="queue-list">
                  {steps.length === 0 ? (
                    <div className="empty-state">暂无点位</div>
                  ) : (
                    steps.map((step, index) => (
                      <div
                        className={selectedStepId === step.id ? "queue-item active" : "queue-item"}
                        key={step.id}
                        onClick={() => selectStep(step)}
                        role="button"
                        tabIndex={0}
                      >
                        <span className="queue-index">{index + 1}</span>
                        <div>
                          <strong>
                            {step.x}, {step.y}
                          </strong>
                          <em>
                            {buttonLabels[step.button]} · {step.interval}ms · 重复 {step.repeats}
                          </em>
                        </div>
                        <div className="queue-actions">
                          <button
                            className="icon-button"
                            disabled={index === 0}
                            onClick={(event) => {
                              event.stopPropagation();
                              moveStep(step.id, -1);
                            }}
                            type="button"
                            aria-label="上移点位"
                          >
                            <ArrowUp />
                          </button>
                          <button
                            className="icon-button"
                            disabled={index === steps.length - 1}
                            onClick={(event) => {
                              event.stopPropagation();
                              moveStep(step.id, 1);
                            }}
                            type="button"
                            aria-label="下移点位"
                          >
                            <ArrowDown />
                          </button>
                          <button
                            className="icon-button"
                            onClick={(event) => {
                              event.stopPropagation();
                              deleteStep(step.id);
                            }}
                            type="button"
                            aria-label="删除点位"
                          >
                            <Trash2 />
                          </button>
                        </div>
                      </div>
                    ))
                  )}
                </div>
                <div className="button-grid compact">
                  <Button className="tool-button neutral" disabled={steps.length === 0} onClick={clearSteps}>
                    <Trash2 />
                    清空
                  </Button>
                </div>
              </Panel>
            </div>
          </TabsContent>

          <TabsContent value="keys" className="page">
            <div className="layout two-columns">
              <Panel title={`固定按键 · ${rhythmLabel(keyVariance)}`}>
                <div className="form-stack">
                  <TextField label="按键" value={keyName} setValue={setKeyName} />
                  <div className="form-grid">
                    <NumberField label="间隔" value={keyInterval} setValue={setKeyInterval} suffix="ms" />
                    <NumberField label="次数" value={keyCount} setValue={setKeyCount} />
                    <NumberField label="按住" value={keyHold} setValue={setKeyHold} suffix="ms" />
                    <NumberField label="浮动" value={keyVariance} setValue={setKeyVariance} suffix="ms" />
                  </div>
                  <div className="button-grid">
                    <Button className="tool-button neutral" disabled>
                      <Keyboard />
                      {keyName || "Space"}
                    </Button>
                    <Button className="tool-button primary" disabled={running} onClick={() => runAction(startKeySingle)}>
                      <Play />
                      开始
                    </Button>
                    <Button className="tool-button danger" disabled={!running} onClick={() => runAction(stopAll)}>
                      <Square />
                      停止
                    </Button>
                  </div>
                </div>
              </Panel>

              <Panel
                title={
                  selectedKeyStep
                    ? `编辑第 ${keySteps.findIndex((step) => step.id === selectedKeyStep.id) + 1} 键 · ${rhythmLabel(keyStepVariance)}`
                    : `按键队列 · ${rhythmLabel(keyStepVariance)}`
                }
              >
                <div className="form-stack">
                  <TextField label="按键" value={keyStepName} setValue={setKeyStepName} />
                  <div className="form-grid">
                    <NumberField label="间隔" value={keyStepInterval} setValue={setKeyStepInterval} suffix="ms" />
                    <NumberField label="重复" value={keyStepRepeats} setValue={setKeyStepRepeats} />
                    <NumberField label="按住" value={keyStepHold} setValue={setKeyStepHold} suffix="ms" />
                    <NumberField label="浮动" value={keyStepVariance} setValue={setKeyStepVariance} suffix="ms" />
                    <NumberField label="循环" value={keyCycles} setValue={setKeyCycles} />
                  </div>
                  <div className="point-actions">
                    <Button className="tool-button neutral" onClick={() => runAction(saveKeyDraftStep)}>
                      {selectedKeyStep ? <Save /> : <Plus />}
                      {selectedKeyStep ? "更新按键" : `加入第 ${keySteps.length + 1} 键`}
                    </Button>
                    <Button
                      className="tool-button primary"
                      disabled={running || keySteps.length === 0}
                      onClick={() => runAction(startKeySequence)}
                    >
                      <Play />
                      运行队列
                    </Button>
                    <Button className="tool-button danger" disabled={!running} onClick={() => runAction(stopAll)}>
                      <Square />
                      停止
                    </Button>
                    <Button className="tool-button neutral" disabled={keySteps.length === 0} onClick={clearKeySteps}>
                      <Trash2 />
                      清空
                    </Button>
                  </div>
                  <div className="queue-list key-list">
                    {keySteps.length === 0 ? (
                      <div className="empty-state">暂无按键</div>
                    ) : (
                      keySteps.map((step, index) => (
                        <div
                          className={selectedKeyStepId === step.id ? "queue-item active" : "queue-item"}
                          key={step.id}
                          onClick={() => selectKeyStep(step)}
                          role="button"
                          tabIndex={0}
                        >
                          <span className="queue-index">{index + 1}</span>
                          <div>
                            <strong>{step.key}</strong>
                            <em>
                              {step.interval}ms · 重复 {step.repeats} · 浮动 {step.variance}ms
                            </em>
                          </div>
                          <div className="queue-actions">
                            <button
                              className="icon-button"
                              disabled={index === 0}
                              onClick={(event) => {
                                event.stopPropagation();
                                moveKeyStep(step.id, -1);
                              }}
                              type="button"
                              aria-label="上移按键"
                            >
                              <ArrowUp />
                            </button>
                            <button
                              className="icon-button"
                              disabled={index === keySteps.length - 1}
                              onClick={(event) => {
                                event.stopPropagation();
                                moveKeyStep(step.id, 1);
                              }}
                              type="button"
                              aria-label="下移按键"
                            >
                              <ArrowDown />
                            </button>
                            <button
                              className="icon-button"
                              onClick={(event) => {
                                event.stopPropagation();
                                deleteKeyStep(step.id);
                              }}
                              type="button"
                              aria-label="删除按键"
                            >
                              <Trash2 />
                            </button>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </Panel>

            </div>
          </TabsContent>

          <TabsContent value="vision" className="page">
            <div className="layout two-columns vision-layout">
              <Panel title="动态录制">
                <div className="vision-screen">
                  {dynamicFrames.length > 0 ? (
                    <img
                      alt="动态捕捉预览"
                      src={dynamicFrames[dynamicFrames.length - 1].image}
                      style={{
                        aspectRatio: `${dynamicFrames[dynamicFrames.length - 1].width} / ${dynamicFrames[dynamicFrames.length - 1].height}`,
                      }}
                    />
                  ) : (
                    <div className="empty-state compact">停止捕捉后显示过程画面</div>
                  )}
                </div>
                <div className="point-actions vision-actions">
                  <Button className="tool-button neutral" disabled={running} onClick={() => runAction(startDynamicCapture)}>
                    <RadioTower />
                    开始捕捉
                  </Button>
                  <Button
                    className="tool-button neutral"
                    disabled={!status.dynamicRecording}
                    onClick={() => runAction(stopDynamicCapture)}
                  >
                    <Square />
                    停止生成
                  </Button>
                  <Button
                    className="tool-button primary"
                    disabled={running || dynamicEvents.length === 0}
                    onClick={() => runAction(() => playDynamicFlow())}
                  >
                    <Play />
                    开始执行
                  </Button>
                  <Button
                    className="tool-button primary"
                    disabled={running || dynamicEvents.length === 0}
                    onClick={() => runAction(() => playDynamicFlow(undefined, "0"))}
                  >
                    <Play />
                    循环执行
                  </Button>
                  <Button className="tool-button danger" disabled={!running} onClick={() => runAction(stopAll)}>
                    <Square />
                    停止
                  </Button>
                </div>
                <div className="form-grid vision-settings">
                  <TextField label="流程名" value={dynamicName} setValue={setDynamicName} />
                  <NumberField label="循环" value={dynamicLoops} setValue={setDynamicLoops} />
                  <NumberField label="帧间隔" value={dynamicFrameInterval} setValue={setDynamicFrameInterval} suffix="ms" />
                  <NumberField label="最大帧" value={dynamicMaxFrames} setValue={setDynamicMaxFrames} />
                  <NumberField label="速度" value={dynamicSpeed} setValue={setDynamicSpeed} />
                  <NumberField label="启动延迟" value={dynamicStartDelay} setValue={setDynamicStartDelay} suffix="s" />
                  <NumberField label="浮动" value={dynamicVariance} setValue={setDynamicVariance} suffix="ms" />
                  <NumberField label="微移" value={dynamicNudgePx} setValue={setDynamicNudgePx} suffix="px" />
                </div>
                <label className="switch-row compact-switch">
                  <span>
                    <strong>执行随机节奏</strong>
                    <em>{dynamicRandom ? `执行时间隔浮动 ${dynamicVariance}ms` : "执行时固定间隔"}</em>
                  </span>
                  <Switch checked={dynamicRandom} onCheckedChange={setDynamicRandom} className="toggle" />
                </label>
                <label className="switch-row compact-switch">
                  <span>
                    <strong>执行轨迹</strong>
                    <em>{dynamicPlayMoves ? "跟随录制轨迹" : "点击后释放鼠标"}</em>
                  </span>
                  <Switch checked={dynamicPlayMoves} onCheckedChange={setDynamicPlayMoves} className="toggle" />
                </label>
                <label className="switch-row compact-switch">
                  <span>
                    <strong>回位微移</strong>
                    <em>{dynamicNudge ? "动作后短移并回原位" : "关闭"}</em>
                  </span>
                  <Switch checked={dynamicNudge} onCheckedChange={setDynamicNudge} className="toggle" />
                </label>
              </Panel>

              <Panel title="步骤确认">
                <div className="form-stack">
                  <TextField label="这一步的目的" value={dynamicStepPurpose} setValue={setDynamicStepPurpose} />
                  <div className="point-actions">
                    <Button
                      className="tool-button neutral"
                      disabled={!selectedDynamicStep}
                      onClick={() => runAction(async () => updateDynamicStepPurpose())}
                    >
                      <Save />
                      确认这步
                    </Button>
                    <Button
                      className="tool-button neutral"
                      disabled={dynamicEvents.length === 0}
                      onClick={() => runAction(async () => confirmDynamicFlow())}
                    >
                      <Download />
                      确认流程
                    </Button>
                    <Button className="tool-button neutral" disabled={dynamicEvents.length === 0} onClick={() => {
                      setDynamicEvents([]);
                      setDynamicFrames([]);
                      setDynamicSteps([]);
                      setSelectedDynamicStepId(null);
                    }}>
                      <Trash2 />
                      清空当前
                    </Button>
                    <Button
                      className="tool-button primary"
                      disabled={running || dynamicEvents.length === 0}
                      onClick={() => runAction(() => playDynamicFlow())}
                    >
                      <Play />
                      开始执行
                    </Button>
                    <Button
                      className="tool-button primary"
                      disabled={running || dynamicEvents.length === 0}
                      onClick={() => runAction(() => playDynamicFlow(undefined, "0"))}
                    >
                      <Play />
                      循环执行
                    </Button>
                  </div>
                  <div className="vision-step-list">
                    {dynamicSteps.length === 0 ? (
                      <div className="empty-state compact">暂无动态步骤</div>
                    ) : (
                      dynamicSteps.map((step) => {
                        const frame = step.frameIndex >= 0 ? dynamicFrames[step.frameIndex] : null;
                        return (
                        <div
                          className={selectedDynamicStepId === step.id ? "vision-step active" : "vision-step"}
                          key={step.id}
                          onClick={() => selectDynamicStep(step)}
                          role="button"
                          tabIndex={0}
                        >
                          {frame ? <img alt={step.label} src={frame.image} /> : <div className="vision-thumb-empty" />}
                          <div>
                            <strong>{step.label}</strong>
                            <span>{step.purpose || "等待确认目的"}</span>
                            <em>{step.t.toFixed(2)}s · {step.detail}</em>
                          </div>
                        </div>
                        );
                      })
                    )}
                  </div>
                  <div className="macro-list dynamic-flow-list">
                    {dynamicFlows.length === 0 ? (
                      <div className="empty-state compact">暂无已确认流程</div>
                    ) : (
                      dynamicFlows.map((flow) => (
                        <div className={selectedDynamicFlowId === flow.id ? "macro-item active" : "macro-item"} key={flow.id}>
                          <div className="macro-info">
                            <strong>{flow.name}</strong>
                            <span>
                              {flow.steps.length} 步 · {formatMacroTime(flow.createdAt)}
                            </span>
                          </div>
                          <div className="macro-actions">
                            <button className="text-button" disabled={running} onClick={() => loadDynamicFlow(flow)} type="button">
                              载入
                            </button>
                            <button
                              className="text-button"
                              disabled={running}
                              onClick={() => runAction(() => playDynamicFlow(flow))}
                              type="button"
                            >
                              开始执行
                            </button>
                            <button
                              className="text-button"
                              disabled={running}
                              onClick={() => runAction(() => playDynamicFlow(flow, "0"))}
                              type="button"
                            >
                              循环
                            </button>
                            <button
                              className="icon-button"
                              onClick={() => deleteDynamicFlow(flow.id)}
                              type="button"
                              aria-label={`删除${flow.name}`}
                            >
                              <Trash2 />
                            </button>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </Panel>

              <Panel title="视觉批处理">
                <div className="form-stack">
                  <div className="form-grid">
                    <TextField label="锚点名称" value={visualLabel} setValue={setVisualLabel} />
                    <TextField label="动作目的" value={visualPurpose} setValue={setVisualPurpose} />
                    <NumberField label="锚点尺寸" value={visualPatchSize} setValue={setVisualPatchSize} suffix="px" />
                    <NumberField label="搜索范围" value={visualSearchRadius} setValue={setVisualSearchRadius} suffix="px" />
                    <NumberField label="匹配阈值" value={visualConfidence} setValue={setVisualConfidence} />
                    <NumberField label="等待" value={visualInterval} setValue={setVisualInterval} suffix="ms" />
                    <NumberField label="最大处理" value={visualBatchMaxItems} setValue={setVisualBatchMaxItems} />
                    <NumberField label="找不到停止" value={visualBatchMissingLimit} setValue={setVisualBatchMissingLimit} />
                    <NumberField label="滚轮步长" value={visualBatchScrollDelta} setValue={setVisualBatchScrollDelta} />
                    <NumberField label="滚动等待" value={visualBatchSettleMs} setValue={setVisualBatchSettleMs} suffix="ms" />
                  </div>
                  <div className="field">
                    <span className="field-label">点击按键</span>
                    <ButtonPicker value={visualButton} onChange={setVisualButton} />
                  </div>
                  <label className="switch-row compact-switch">
                    <span>
                      <strong>每项后滚动</strong>
                      <em>{visualBatchScrollAfterItem ? "处理完一项后滚到下一项" : "只在找不到目标时滚动"}</em>
                    </span>
                    <Switch
                      checked={visualBatchScrollAfterItem}
                      onCheckedChange={setVisualBatchScrollAfterItem}
                      className="toggle"
                    />
                  </label>
                  <div className="point-actions">
                    <Button className="tool-button neutral" onClick={() => runAction(captureVisualStep)}>
                      <Crosshair />
                      捕捉锚点
                    </Button>
                    <Button className="tool-button neutral" disabled={!selectedVisualStep} onClick={() => runAction(testVisualStep)}>
                      <RadioTower />
                      测试选中
                    </Button>
                    <Button className="tool-button primary" disabled={running || visualSteps.length === 0} onClick={() => runAction(playVisualBatch)}>
                      <Play />
                      批量执行
                    </Button>
                    <Button className="tool-button neutral" disabled={running || visualSteps.length === 0} onClick={() => runAction(playVisualWorkflow)}>
                      <Play />
                      顺序执行
                    </Button>
                    <Button className="tool-button danger" disabled={!running} onClick={() => runAction(stopAll)}>
                      <Square />
                      停止
                    </Button>
                    <Button className="tool-button neutral" disabled={visualSteps.length === 0} onClick={clearVisualSteps}>
                      <Trash2 />
                      清空
                    </Button>
                  </div>
                  {lastVisualMatch ? <div className="vision-match">{lastVisualMatch}</div> : null}
                  <div className="vision-step-list batch-step-list">
                    {visualSteps.length === 0 ? (
                      <div className="empty-state compact">先把鼠标放到目标项或动作按钮上，再捕捉锚点</div>
                    ) : (
                      visualSteps.map((step, index) => (
                        <div
                          className={selectedVisualStepId === step.id ? "vision-step active" : "vision-step"}
                          key={step.id}
                          onClick={() => selectVisualStep(step)}
                          role="button"
                          tabIndex={0}
                        >
                          <img alt={step.label} src={step.anchor.preview} />
                          <div>
                            <strong>{index === 0 ? `目标 · ${step.label}` : `动作 ${index} · ${step.label}`}</strong>
                            <span>{step.purpose || "未设置目的"}</span>
                            <em>{step.searchRadius}px · {step.confidence} · {buttonLabels[step.button]}</em>
                          </div>
                          <div className="queue-actions">
                            <button
                              className="icon-button"
                              disabled={index === 0}
                              onClick={(event) => {
                                event.stopPropagation();
                                moveVisualStep(step.id, -1);
                              }}
                              type="button"
                              aria-label="上移视觉锚点"
                            >
                              <ArrowUp />
                            </button>
                            <button
                              className="icon-button"
                              disabled={index === visualSteps.length - 1}
                              onClick={(event) => {
                                event.stopPropagation();
                                moveVisualStep(step.id, 1);
                              }}
                              type="button"
                              aria-label="下移视觉锚点"
                            >
                              <ArrowDown />
                            </button>
                            <button
                              className="icon-button"
                              onClick={(event) => {
                                event.stopPropagation();
                                deleteVisualStep(step.id);
                              }}
                              type="button"
                              aria-label="删除视觉锚点"
                            >
                              <Trash2 />
                            </button>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </Panel>
            </div>
          </TabsContent>

          <TabsContent value="macro" className="page">
            <div className="layout two-columns">
              <Panel title={`鼠标/按键宏 · ${rhythmLabel(macroVariance, macroRandom)}`}>
                <div className="macro-summary">
                  <span>事件</span>
                  <strong>{status.macroEvents}</strong>
                </div>
                <div className="form-grid">
                  <NumberField label="循环" value={macroLoops} setValue={setMacroLoops} />
                  <NumberField label="速度" value={macroSpeed} setValue={setMacroSpeed} />
                  <NumberField label="启动延迟" value={macroStartDelay} setValue={setMacroStartDelay} suffix="s" />
                  <NumberField label="浮动" value={macroVariance} setValue={setMacroVariance} suffix="ms" />
                  <NumberField label="微移" value={macroNudgePx} setValue={setMacroNudgePx} suffix="px" />
                </div>
                <label className="switch-row compact-switch">
                  <span>
                    <strong>执行随机节奏</strong>
                    <em>{macroRandom ? `执行时间隔浮动 ${macroVariance}ms` : "执行时固定间隔"}</em>
                  </span>
                  <Switch checked={macroRandom} onCheckedChange={setMacroRandom} className="toggle" />
                </label>
                <label className="switch-row compact-switch">
                  <span>
                    <strong>回位微移</strong>
                    <em>{macroNudge ? `移动后回到原位` : "关闭"}</em>
                  </span>
                  <Switch checked={macroNudge} onCheckedChange={setMacroNudge} className="toggle" />
                </label>
                <label className="switch-row">
                  <span>
                    <strong>鼠标轨迹</strong>
                    <em>{playMoves ? "执行移动轨迹" : "点击后释放鼠标"}</em>
                  </span>
                  <Switch checked={playMoves} onCheckedChange={setPlayMoves} className="toggle" />
                </label>
                <div className="button-grid">
                  <Button
                    className="tool-button primary"
                    disabled={status.playingMacro || status.dynamicRecording || (running && !status.recording)}
                    onClick={() => runAction(toggleRecord)}
                  >
                    <RadioTower />
                    {status.recording ? "停止录制" : "开始录制"}
                  </Button>
                  <Button
                    className="tool-button neutral"
                    disabled={running || status.macroEvents === 0}
                    onClick={() => runAction(playMacro)}
                  >
                    <Play />
                    开始执行
                  </Button>
                  <Button
                    className="tool-button neutral"
                    disabled={running || status.macroEvents === 0}
                    onClick={() => runAction(() => playMacro("0"))}
                  >
                    <Play />
                    循环执行
                  </Button>
                  <Button className="tool-button danger" disabled={!running} onClick={() => runAction(stopAll)}>
                    <Square />
                    停止
                  </Button>
                </div>
              </Panel>

              <Panel title="已保存宏">
                <div className="file-grid">
                  <Button
                    className="tool-button neutral"
                    disabled={status.macroEvents === 0}
                    onClick={() => runAction(saveMacro)}
                  >
                    <Download />
                    保存当前宏
                  </Button>
                  <Button className="tool-button neutral" onClick={() => fileRef.current?.click()}>
                    <Upload />
                    导入文件
                  </Button>
                  <Button
                    className="tool-button danger"
                    disabled={status.macroEvents === 0}
                    onClick={() => runAction(clearCurrentMacro)}
                  >
                    <Trash2 />
                    清空当前
                  </Button>
                </div>
                <div className="macro-list">
                  {savedMacros.length === 0 ? (
                    <div className="empty-state compact">暂无已保存宏</div>
                  ) : (
                    savedMacros.map((macro) => (
                      <div
                        className={selectedMacroId === macro.id ? "macro-item active" : "macro-item"}
                        key={macro.id}
                      >
                        <div className="macro-info">
                          <strong>{macro.name}</strong>
                          <span>
                            {macro.events.length} 个事件 · {formatMacroTime(macro.createdAt)}
                          </span>
                        </div>
                        <div className="macro-actions">
                          <button
                            className="text-button"
                            disabled={running}
                            onClick={() => runAction(() => loadSavedMacro(macro))}
                            type="button"
                          >
                            载入
                          </button>
                          <button
                            className="text-button"
                            disabled={running}
                            onClick={() => runAction(() => startSavedMacro(macro))}
                            type="button"
                          >
                            开始执行
                          </button>
                          <button
                            className="text-button"
                            disabled={running}
                            onClick={() => runAction(() => startSavedMacro(macro, "0"))}
                            type="button"
                          >
                            循环
                          </button>
                          <button
                            className="icon-button"
                            onClick={() => runAction(() => deleteSavedMacro(macro.id))}
                            type="button"
                            aria-label={`删除${macro.name}`}
                          >
                            <Trash2 />
                          </button>
                        </div>
                      </div>
                    ))
                  )}
                </div>
                <input
                  ref={fileRef}
                  hidden
                  type="file"
                  accept="application/json"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file) void runAction(() => loadMacro(file));
                  }}
                />
              </Panel>
            </div>
          </TabsContent>

          <footer className="footer-status">{footerText(status)}</footer>
        </section>
      </Tabs>
    </main>
  );
}
