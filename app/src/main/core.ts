import { spawn, type ChildProcessByStdio } from 'child_process'
import fs from 'fs'
import path from 'path'
import type { Readable, Writable } from 'stream'
import { StringDecoder } from 'string_decoder'

export const DEFAULT_REQUEST_TIMEOUT_MS = 30_000
export const DEFAULT_SHUTDOWN_TIMEOUT_MS = 3_000
export const DEFAULT_CRASH_WINDOW_MS = 60_000
export const DEFAULT_LOG_MAX_BYTES = 5 * 1024 * 1024

const MAX_EARLY_FINISHED_JOB_IDS = 256
const FORCE_KILL_WAIT_MS = 1_000

export type CoreState = 'idle' | 'running' | 'failed' | 'stopped'
export type LogLevel = 'info' | 'warn' | 'error'

export interface CoreRpcErrorData {
  readonly kind?: string
  readonly details?: unknown
  readonly hint?: string | null
}

export class CoreRpcError extends Error {
  readonly code: number
  readonly data?: CoreRpcErrorData

  constructor(message: string, code: number, data?: CoreRpcErrorData) {
    super(message)
    this.name = 'CoreRpcError'
    this.code = code
    this.data = data
  }
}

export class CoreTimeoutError extends Error {
  readonly method: string
  readonly timeoutMs: number

  constructor(method: string, timeoutMs: number) {
    super(`Core RPC request '${method}' timed out after ${timeoutMs} ms`)
    this.name = 'CoreTimeoutError'
    this.method = method
    this.timeoutMs = timeoutMs
  }
}

export class CoreCrashedError extends Error {
  readonly code: number | null
  readonly signal: NodeJS.Signals | null
  readonly restarting: boolean

  constructor(
    message: string,
    code: number | null,
    signal: NodeJS.Signals | null,
    restarting: boolean
  ) {
    super(message)
    this.name = 'CoreCrashedError'
    this.code = code
    this.signal = signal
    this.restarting = restarting
  }
}

export interface CoreCrashEvent {
  readonly code: number | null
  readonly signal: NodeJS.Signals | null
  readonly message: string
  readonly restarting: boolean
}

export interface CoreCommand {
  readonly command: string
  readonly args: readonly string[]
}

export interface CoreCommandOptions {
  readonly isPackaged: boolean
  readonly repoRoot?: string
  readonly resourcesPath?: string
  readonly platform?: NodeJS.Platform
}

export interface CoreEnvOptions {
  readonly userDataDir: string
  readonly isPackaged: boolean
  readonly repoRoot?: string
  readonly resourcesPath?: string
  readonly storageDir?: string | null
  readonly baseEnv?: NodeJS.ProcessEnv
}

export interface PowerSaveBlockerLike {
  start(type: 'prevent-app-suspension' | 'prevent-display-sleep'): number
  stop(id: number): unknown
  isStarted(id: number): boolean
}

export interface KillProcessTreeOptions {
  readonly platform?: NodeJS.Platform
  readonly spawnFn?: typeof spawn
  readonly killFn?: typeof process.kill
}

export type CoreNotificationListener = (method: string, params: unknown) => void

export interface CoreProcessManagerOptions {
  readonly userDataDir: string
  readonly isPackaged: boolean
  readonly repoRoot?: string
  readonly resourcesPath?: string
  readonly storageDir?: string | null
  readonly commandOverride?: CoreCommand
  readonly baseEnv?: NodeJS.ProcessEnv
  readonly powerSaveBlocker?: PowerSaveBlockerLike
  readonly defaultTimeoutMs?: number
  readonly shutdownTimeoutMs?: number
  readonly crashWindowMs?: number
  readonly maxLogBytes?: number
  readonly now?: () => number
  readonly log?: (level: LogLevel, message: string) => void
  readonly platform?: NodeJS.Platform
}

interface PendingRequest {
  readonly method: string
  readonly timer: ReturnType<typeof setTimeout>
  readonly resolve: (value: unknown) => void
  readonly reject: (reason: unknown) => void
}

type CoreChild = ChildProcessByStdio<Writable, Readable, Readable>

export function defaultRepoRoot(): string {
  // Works from both app/src/main (Vitest) and app/out/main (electron-vite build).
  return path.resolve(__dirname, '../../..')
}

export function resolveCoreCommand(options: CoreCommandOptions): CoreCommand {
  const platform = options.platform ?? process.platform
  if (options.isPackaged) {
    const resourcesPath = options.resourcesPath ?? process.resourcesPath
    const exeName = platform === 'win32' ? 'skald-core.exe' : 'skald-core'
    return {
      command: path.join(resourcesPath, 'core', exeName),
      args: []
    }
  }

  const repoRoot = options.repoRoot ?? defaultRepoRoot()
  const pythonPath =
    platform === 'win32'
      ? path.join(repoRoot, 'core', '.venv', 'Scripts', 'python.exe')
      : path.join(repoRoot, 'core', '.venv', 'bin', 'python')
  return {
    command: pythonPath,
    args: ['-m', 'skald_core']
  }
}

export function buildCoreEnv(options: CoreEnvOptions): NodeJS.ProcessEnv {
  const env: NodeJS.ProcessEnv = { ...(options.baseEnv ?? process.env) }
  env.SKALD_LOG_DIR = path.join(options.userDataDir, 'logs')
  env.SKALD_DATA_DIR = options.userDataDir
  env.SKALD_VENDOR = options.isPackaged
    ? (options.resourcesPath ?? process.resourcesPath)
    : path.join(options.repoRoot ?? defaultRepoRoot(), 'vendor')

  const customStorageDir = options.storageDir?.trim()
  if (customStorageDir) {
    env.SKALD_STORAGE_DIR = path.resolve(customStorageDir)
  } else {
    delete env.SKALD_STORAGE_DIR
  }

  return env
}

export class RotatingLogWriter {
  private readonly filePath: string
  private readonly maxBytes: number
  private currentSize: number
  private dirEnsured = false

  constructor(filePath: string, maxBytes: number = DEFAULT_LOG_MAX_BYTES) {
    this.filePath = filePath
    this.maxBytes = maxBytes
    try {
      this.currentSize = fs.statSync(filePath).size
    } catch {
      this.currentSize = 0
    }
  }

  write(chunk: Buffer | string): void {
    const buf = typeof chunk === 'string' ? Buffer.from(chunk, 'utf8') : chunk
    if (buf.length === 0) {
      return
    }
    try {
      if (!this.dirEnsured) {
        fs.mkdirSync(path.dirname(this.filePath), { recursive: true })
        this.dirEnsured = true
      }
      if (this.currentSize > 0 && this.currentSize + buf.length > this.maxBytes) {
        const backupPath = `${this.filePath}.1`
        fs.rmSync(backupPath, { force: true })
        fs.renameSync(this.filePath, backupPath)
        this.currentSize = 0
      }
      // Append without holding an open fd so rotation works cleanly on Windows.
      fs.appendFileSync(this.filePath, buf)
      this.currentSize += buf.length
    } catch {
      // Never crash the main process because the log file could not be written.
    }
  }

  writeLine(message: string): void {
    this.write(`${new Date().toISOString()} ${message}\n`)
  }
}

export async function killProcessTree(
  pid: number | undefined,
  options: KillProcessTreeOptions = {}
): Promise<void> {
  if (!pid || pid <= 0) {
    return
  }

  const platform = options.platform ?? process.platform
  const spawnFn = options.spawnFn ?? spawn
  const killFn = options.killFn ?? process.kill.bind(process)

  if (platform === 'win32') {
    await new Promise<void>((resolve) => {
      let settled = false
      const done = (): void => {
        if (!settled) {
          settled = true
          resolve()
        }
      }
      try {
        const killer = spawnFn('taskkill', ['/PID', String(pid), '/T', '/F'], {
          stdio: 'ignore',
          windowsHide: true
        })
        killer.once('close', done)
        killer.once('error', () => {
          try {
            killFn(pid, 'SIGKILL')
          } catch {
            // Process may already have exited.
          }
          done()
        })
      } catch {
        try {
          killFn(pid, 'SIGKILL')
        } catch {
          // Process may already have exited.
        }
        done()
      }
    })
    return
  }

  try {
    killFn(-pid, 'SIGKILL')
  } catch (err) {
    const code = (err as NodeJS.ErrnoException | undefined)?.code
    if (code !== 'ESRCH') {
      try {
        killFn(pid, 'SIGKILL')
      } catch {
        // Process may already have exited.
      }
    }
  }
}

export class RenderPowerSaveGuard {
  private readonly blocker: PowerSaveBlockerLike
  private readonly activeJobs = new Set<string>()
  private blockerId: number | null = null

  constructor(blocker: PowerSaveBlockerLike) {
    this.blocker = blocker
  }

  addJob(jobId: string): void {
    if (!jobId) {
      return
    }
    this.activeJobs.add(jobId)
    if (this.blockerId === null) {
      this.blockerId = this.blocker.start('prevent-app-suspension')
    }
  }

  removeJob(jobId: string): void {
    if (!this.activeJobs.delete(jobId)) {
      return
    }
    if (this.activeJobs.size === 0) {
      this.stopBlocker()
    }
  }

  clear(): void {
    this.activeJobs.clear()
    this.stopBlocker()
  }

  isBlocking(): boolean {
    return this.blockerId !== null
  }

  activeJobCount(): number {
    return this.activeJobs.size
  }

  private stopBlocker(): void {
    if (this.blockerId === null) {
      return
    }
    const id = this.blockerId
    this.blockerId = null
    if (this.blocker.isStarted(id)) {
      this.blocker.stop(id)
    }
  }
}

function defaultStderrLog(level: LogLevel, message: string): void {
  process.stderr.write(`${new Date().toISOString()} [${level.toUpperCase()}] ${message}\n`)
}

function extractJobId(value: unknown): string | null {
  if (!value || typeof value !== 'object') {
    return null
  }
  const jobId = (value as Record<string, unknown>).job_id
  return typeof jobId === 'string' && jobId.length > 0 ? jobId : null
}

function formatExitReason(code: number | null, signal: NodeJS.Signals | null): string {
  if (signal) {
    return `terminated by signal ${signal}`
  }
  if (code !== null) {
    return `exited with code ${code}`
  }
  return 'exited unexpectedly'
}

export class CoreProcessManager {
  private readonly options: CoreProcessManagerOptions
  private readonly platform: NodeJS.Platform
  private readonly defaultTimeoutMs: number
  private readonly shutdownTimeoutMs: number
  private readonly crashWindowMs: number
  private readonly now: () => number
  private readonly log: (level: LogLevel, message: string) => void
  private readonly coreLog: RotatingLogWriter
  private readonly powerSave: RenderPowerSaveGuard | null
  private readonly pending = new Map<number, PendingRequest>()
  private readonly listeners = new Set<CoreNotificationListener>()
  private readonly finishedJobIds = new Set<string>()
  private crashTimestamps: number[] = []

  private child: CoreChild | null = null
  private state: CoreState = 'idle'
  private lastError: Error | null = null
  private shuttingDown = false
  private shutdownPromise: Promise<void> | null = null
  private nextId = 1

  constructor(options: CoreProcessManagerOptions) {
    this.options = options
    this.platform = options.platform ?? process.platform
    this.defaultTimeoutMs = options.defaultTimeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS
    this.shutdownTimeoutMs = options.shutdownTimeoutMs ?? DEFAULT_SHUTDOWN_TIMEOUT_MS
    this.crashWindowMs = options.crashWindowMs ?? DEFAULT_CRASH_WINDOW_MS
    this.now = options.now ?? Date.now
    this.log = options.log ?? defaultStderrLog
    const logDir = path.join(options.userDataDir, 'logs')
    this.coreLog = new RotatingLogWriter(path.join(logDir, 'core.log'), options.maxLogBytes)
    this.powerSave = options.powerSaveBlocker
      ? new RenderPowerSaveGuard(options.powerSaveBlocker)
      : null
  }

  start(): void {
    if (this.state === 'running' && this.child !== null) {
      return
    }
    this.shuttingDown = false
    this.shutdownPromise = null
    this.lastError = null
    this.spawnChild()
  }

  getState(): CoreState {
    return this.state
  }

  getLastError(): Error | null {
    return this.lastError
  }

  getPid(): number | null {
    return this.child?.pid ?? null
  }

  isPowerSaveBlocking(): boolean {
    return this.powerSave?.isBlocking() ?? false
  }

  onNotification(listener: CoreNotificationListener): () => void {
    this.listeners.add(listener)
    return () => {
      this.listeners.delete(listener)
    }
  }

  request<T = unknown>(
    method: string,
    params?: Record<string, unknown>,
    options: { timeoutMs?: number } = {}
  ): Promise<T> {
    if (this.shuttingDown) {
      return Promise.reject(new Error(`Core is shutting down; cannot call '${method}'`))
    }
    if (this.state === 'failed') {
      const detail = this.lastError ? `: ${this.lastError.message}` : ''
      return Promise.reject(new Error(`Core is unavailable${detail}`))
    }
    if (!this.child || this.state !== 'running') {
      return Promise.reject(new Error(`Core is not running; cannot call '${method}'`))
    }

    const id = this.nextId++
    const timeoutMs = options.timeoutMs ?? this.defaultTimeoutMs
    const payload = JSON.stringify({
      jsonrpc: '2.0',
      id,
      method,
      ...(params !== undefined ? { params } : {})
    })

    return new Promise<T>((resolve, reject) => {
      const timer = setTimeout(() => {
        if (!this.pending.delete(id)) {
          return
        }
        reject(new CoreTimeoutError(method, timeoutMs))
      }, timeoutMs)

      this.pending.set(id, {
        method,
        timer,
        resolve: (value) => resolve(value as T),
        reject
      })

      try {
        this.child?.stdin.write(`${payload}\n`, 'utf8')
      } catch (err) {
        if (this.pending.delete(id)) {
          clearTimeout(timer)
          reject(err)
        }
      }
    })
  }

  shutdown(): Promise<void> {
    if (this.shutdownPromise) {
      return this.shutdownPromise
    }

    this.shuttingDown = true
    this.clearPowerSave()

    const child = this.child
    if (!child) {
      this.rejectAllPending(new Error('Core is shutting down'))
      this.state = 'stopped'
      this.shutdownPromise = Promise.resolve()
      return this.shutdownPromise
    }

    this.rejectAllPending(new Error('Core is shutting down'))

    this.shutdownPromise = (async () => {
      const exited = new Promise<void>((resolve) => {
        if (child.exitCode !== null || child.signalCode !== null) {
          resolve()
          return
        }
        child.once('exit', () => resolve())
        child.once('error', () => resolve())
      })

      const shutdownMsg = JSON.stringify({
        jsonrpc: '2.0',
        id: this.nextId++,
        method: 'system.shutdown'
      })
      try {
        child.stdin.write(`${shutdownMsg}\n`, 'utf8')
      } catch {
        // Proceed to timeout / tree kill if stdin is already closed.
      }

      let timer: ReturnType<typeof setTimeout> | undefined
      const timedOut = await Promise.race([
        exited.then(() => false),
        new Promise<boolean>((resolve) => {
          timer = setTimeout(() => resolve(true), this.shutdownTimeoutMs)
        })
      ])
      if (timer) {
        clearTimeout(timer)
      }

      if (timedOut) {
        this.log(
          'warn',
          `Core did not exit within ${this.shutdownTimeoutMs} ms; killing process tree (pid=${child.pid ?? 'unknown'})`
        )
        await killProcessTree(child.pid, { platform: this.platform })
        let waitTimer: ReturnType<typeof setTimeout> | undefined
        await Promise.race([
          exited,
          new Promise<void>((resolve) => {
            waitTimer = setTimeout(resolve, FORCE_KILL_WAIT_MS)
          })
        ])
        if (waitTimer) {
          clearTimeout(waitTimer)
        }
      }

      if (this.child === child) {
        this.child = null
      }
      this.state = 'stopped'
      this.clearPowerSave()
    })()

    return this.shutdownPromise
  }

  private spawnChild(): void {
    const resolved =
      this.options.commandOverride ??
      resolveCoreCommand({
        isPackaged: this.options.isPackaged,
        repoRoot: this.options.repoRoot,
        resourcesPath: this.options.resourcesPath,
        platform: this.platform
      })

    const env = buildCoreEnv({
      userDataDir: this.options.userDataDir,
      isPackaged: this.options.isPackaged,
      repoRoot: this.options.repoRoot,
      resourcesPath: this.options.resourcesPath,
      storageDir: this.options.storageDir,
      baseEnv: this.options.baseEnv
    })

    const isWindows = this.platform === 'win32'
    const child = spawn(resolved.command, [...resolved.args], {
      env,
      stdio: ['pipe', 'pipe', 'pipe'],
      shell: false,
      // POSIX: detached puts core + workers in a new process group for kill(-pid).
      // Windows: windowsHide hides the console window; taskkill /T /F kills the tree.
      detached: !isWindows,
      windowsHide: isWindows
    })

    this.child = child
    this.state = 'running'

    child.stdin.on('error', (err) => {
      if (!this.shuttingDown) {
        this.log('warn', `Core stdin error: ${err.message}`)
      }
    })

    const decoder = new StringDecoder('utf8')
    let lineBuffer = ''

    child.stdout.on('data', (chunk: Buffer) => {
      lineBuffer += decoder.write(chunk)
      let newlineIndex = lineBuffer.indexOf('\n')
      while (newlineIndex !== -1) {
        const rawLine = lineBuffer.slice(0, newlineIndex)
        lineBuffer = lineBuffer.slice(newlineIndex + 1)
        this.handleStdoutLine(rawLine)
        newlineIndex = lineBuffer.indexOf('\n')
      }
    })

    child.stdout.on('end', () => {
      lineBuffer += decoder.end()
      if (lineBuffer.length > 0) {
        this.handleStdoutLine(lineBuffer)
        lineBuffer = ''
      }
    })

    child.stderr.on('data', (chunk: Buffer) => {
      this.coreLog.write(chunk)
    })

    let handled = false
    const handleUnexpectedTermination = (
      code: number | null,
      signal: NodeJS.Signals | null,
      spawnError?: Error
    ): void => {
      if (handled || child !== this.child) {
        return
      }
      handled = true

      if (this.shuttingDown) {
        this.child = null
        this.clearPowerSave()
        return
      }

      this.child = null
      this.clearPowerSave()

      const now = this.now()
      this.crashTimestamps = this.crashTimestamps.filter((ts) => now - ts < this.crashWindowMs)
      this.crashTimestamps.push(now)

      const restarting = this.crashTimestamps.length < 2
      const reason = spawnError
        ? `failed to start core: ${spawnError.message}`
        : `core ${formatExitReason(code, signal)}`
      const crashError = new CoreCrashedError(reason, code, signal, restarting)

      if (restarting) {
        this.log('warn', `${reason}; restarting once`)
      } else {
        this.state = 'failed'
        this.lastError = crashError
        this.log('error', `${reason}; crashed twice within ${this.crashWindowMs} ms, staying down`)
      }

      this.rejectAllPending(crashError)

      if (restarting) {
        this.spawnChild()
      }

      const event: CoreCrashEvent = {
        code,
        signal,
        message: reason,
        restarting
      }
      this.emitNotification('core.crashed', event)
    }

    child.once('error', (err) => {
      handleUnexpectedTermination(null, null, err)
    })

    child.once('exit', (code, signal) => {
      handleUnexpectedTermination(code, signal)
    })
  }

  private handleStdoutLine(rawLine: string): void {
    const line = rawLine.replace(/\r$/, '')
    if (!line.trim()) {
      return
    }

    let parsed: unknown
    try {
      parsed = JSON.parse(line)
    } catch {
      this.log('warn', `Ignoring malformed core stdout line: ${line.slice(0, 200)}`)
      return
    }

    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      this.log('warn', `Ignoring non-object core stdout message: ${line.slice(0, 200)}`)
      return
    }

    const msg = parsed as Record<string, unknown>
    if (typeof msg.id === 'number') {
      const pending = this.pending.get(msg.id)
      if (!pending) {
        // Timed-out or cancelled request's late response.
        return
      }
      if ('error' in msg && msg.error && typeof msg.error === 'object') {
        this.pending.delete(msg.id)
        clearTimeout(pending.timer)
        const errObj = msg.error as Record<string, unknown>
        const message = typeof errObj.message === 'string' ? errObj.message : 'Core RPC error'
        const code = typeof errObj.code === 'number' ? errObj.code : -32000
        const data =
          errObj.data && typeof errObj.data === 'object'
            ? (errObj.data as CoreRpcErrorData)
            : undefined
        pending.reject(new CoreRpcError(message, code, data))
        return
      }
      if ('result' in msg) {
        this.pending.delete(msg.id)
        clearTimeout(pending.timer)
        if (pending.method.startsWith('render.')) {
          this.trackRenderJob(msg.result)
        }
        pending.resolve(msg.result)
        return
      }
      this.log('warn', `Ignoring malformed core RPC response for id=${msg.id}`)
      return
    }

    if (msg.id === undefined && typeof msg.method === 'string' && msg.method.length > 0) {
      if (msg.method === 'job.finished') {
        this.handleJobFinished(msg.params)
      }
      this.emitNotification(msg.method, msg.params)
      return
    }

    this.log('warn', `Ignoring unrecognized core stdout message: ${line.slice(0, 200)}`)
  }

  private trackRenderJob(result: unknown): void {
    if (!this.powerSave) {
      return
    }
    const jobId = extractJobId(result)
    if (!jobId) {
      return
    }
    if (this.finishedJobIds.delete(jobId)) {
      return
    }
    this.powerSave.addJob(jobId)
  }

  private handleJobFinished(params: unknown): void {
    if (!this.powerSave) {
      return
    }
    const jobId = extractJobId(params)
    if (!jobId) {
      return
    }
    const countBefore = this.powerSave.activeJobCount()
    this.powerSave.removeJob(jobId)
    // If job.finished raced ahead of the render.* response, remember it briefly.
    if (this.powerSave.activeJobCount() === countBefore) {
      this.finishedJobIds.add(jobId)
      if (this.finishedJobIds.size > MAX_EARLY_FINISHED_JOB_IDS) {
        const oldest = this.finishedJobIds.values().next().value
        if (oldest !== undefined) {
          this.finishedJobIds.delete(oldest)
        }
      }
    }
  }

  private clearPowerSave(): void {
    this.finishedJobIds.clear()
    this.powerSave?.clear()
  }

  private emitNotification(method: string, params: unknown): void {
    for (const listener of this.listeners) {
      try {
        listener(method, params)
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err)
        this.log('error', `Error in core notification listener for '${method}': ${msg}`)
      }
    }
  }

  private rejectAllPending(reason: Error): void {
    for (const [id, entry] of this.pending) {
      clearTimeout(entry.timer)
      this.pending.delete(id)
      entry.reject(reason)
    }
  }
}
