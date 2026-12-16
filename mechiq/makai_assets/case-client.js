/* Session transport and recovery data stay separate from rendering. */
export const SAFETY_FLAGS = Object.freeze([
  "fire_or_smoke", "braking_loss", "steering_loss",
  "critical_oil_pressure", "overheating_warning"
]);
const POST_PATHS = new Set(["/api/session", "/api/action", "/api/chat", "/api/chat/cancel"]);

export async function request(path, payload, timeout = 12000, signal = null) {
  if (!POST_PATHS.has(path)) throw new Error("Unknown local request.");
  const controller = new AbortController();
  const abort = () => controller.abort(signal?.reason);
  if (signal?.aborted) abort();
  else signal?.addEventListener("abort", abort, {once: true});
  const timer = setTimeout(() => controller.abort(new DOMException("Request timed out", "TimeoutError")), timeout);
  try {
    const response = await fetch(path, {
      method: "POST", headers: {"Content-Type": "application/json"},
      credentials: "same-origin", body: JSON.stringify(payload),
      cache: "no-store", signal: controller.signal
    });
    let result;
    try {result = await response.json();}
    catch {
      if (controller.signal.aborted) throw controller.signal.reason;
      throw new Error("The server returned an unreadable response. Please retry.");
    }
    if (controller.signal.aborted) throw controller.signal.reason;
    // Every local endpoint returns a JSON object, never a scalar or array.
    // Do not pass malformed success values to the case state or infer recovery.
    if (result === null || typeof result !== "object" || Array.isArray(result)) {
      if (response.ok) throw new Error("The server returned an unreadable response. Please retry.");
      result = {};
    }
    if (!response.ok) {
      const error = new Error(typeof result.error === "string" ? result.error : "Request failed. Please retry.");
      error.status = response.status;
      error.code = typeof result.code === "string" ? result.code : "";
      error.recoverable = result.recoverable === true;
      throw error;
    }
    return result;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", abort);
  }
}

export function reportedFlags(state) {
  const flags = new Set();
  for (const flag of SAFETY_FLAGS) {
    if (state?.answers?.[flag] === "present" ||
        state?.hazards?.some(report => report.flag === flag)) flags.add(flag);
  }
  return flags;
}

export function sessionFailure(error) {
  if (error.status !== 410 || !["session_expired", "session_unavailable", "session_retired"].includes(error.code)) return null;
  return {code: error.code, recoverable: error.recoverable, message: error.message};
}

export function recoveryPayload(state, {historyLost = false, pending = [], vehicle = {}} = {}) {
  if (!state?.session) throw new Error("No previous conversation is available.");
  if (!historyLost) return {previous_session: state.session, recover: true};
  const flags = reportedFlags(state);
  for (const flag of pending) if (SAFETY_FLAGS.includes(flag)) flags.add(flag);
  // History-loss recovery reports positive indicators again. It cannot assert
  // absence, reproduce a trusted event history, or supply server timestamps.
  const knownVehicle = Object.keys(state.reported_vehicle || {}).length ? state.reported_vehicle : vehicle;
  const reportedVehicle = {};
  for (const key of ["make", "model", "model_year", "market", "powertrain", "engine", "transmission"]) {
    if (typeof knownVehicle[key] === "string" && knownVehicle[key].trim()) reportedVehicle[key] = knownVehicle[key].trim();
  }
  return {
    previous_session: state.session, acknowledge_history_loss: true,
    reported_hazards: [...flags], vehicle: reportedVehicle
  };
}
