// @vitest-environment node
import { EventEmitter } from 'events'
import fs from 'fs'
import os from 'os'
import path from 'path'
import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  buildCoreEnv,
  CoreCrashedError,
  CoreProcessManager,
  CoreRpcError,
  CoreTimeoutError,
  DEFAULT_REQUEST_TIMEOUT_MS,
  DEFAULT_SHUTDOWN_TIMEOUT_MS,
  killProcessTree,
  RenderPowerSaveGuard,
  resolveCoreCommand,
  type CoreCrashEvent,
  type PowerSaveBlockerLike
} from './core'

const FAKE_CORE_SCRIPT = path.resolve(__dirname, 'test-fixtures', 'fake-core.mjs')

const tempDirs: string[] = []
const managers: CoreProcessManager[] = []

function makeTempDir(prefix = 'skald-core-test-'): string {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), prefix))
  tempDirs.push(dir)
  return dir
}

function createFakePowerSaveBlocker(): PowerSaveBlockerLike & {
  starts: string[]
  stops: number[]
  active: Set<number>
} {
  let nextId = 1
  const starts: string[] = []
  const stops: number[] = []
  const active = new Set<number>()
  return {
    starts,
    stops,
    active,
    start(type) {
      const id = nextId++
      starts.push(type)
      active.add(id)
      return id
    },
    stop(id) {
      stops.push(id)
      return active.delete(id)
    },
    isStarted(id) {
      return active.has(id)
    }
  }
}

function createManager(
  overrides: Partial<ConstructorParameters<typeof CoreProcessManager>[0]> = {}
): {
  manager: CoreProcessManager
  userDataDir: string
  logs: Array<{ level: string; message: string }>
} {
  const userDataDir = overrides.userDataDir ?? makeTempDir()
  const logs: Array<{ level: string; message: string }> = []
  const manager = new CoreProcessManager({
    userDataDir,
    isPackaged: false,
    commandOverride: { command: process.execPath, args: [FAKE_CORE_SCRIPT] },
    log: (level, message) => {
      logs.push({ level, message })
    },
    ...overrides
  })
  managers.push(manager)
  return { manager, userDataDir, logs }
}

function isProcessAlive(pid: number): boolean {
  try {
    process.kill(pid, 0)
    return true
  } catch (err) {
    return (err as NodeJS.ErrnoException).code !== 'ESRCH'
  }
}

async function waitForExit(pid: number, timeoutMs = 3_000): Promise<void> {
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    if (!isProcessAlive(pid)) {
      return
    }
    await new Promise((resolve) => setTimeout(resolve, 25))
  }
  throw new Error(`Process ${pid} did not exit within ${timeoutMs} ms`)
}

afterEach(async () => {
  while (managers.length > 0) {
    const manager = managers.pop()!
    await manager.shutdown()
  }
  while (tempDirs.length > 0) {
    const dir = tempDirs.pop()!
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

describe('core command and environment resolution', () => {
  it('resolves dev and production commands on POSIX and Windows including paths with spaces', () => {
    const repoRoot = path.join('/tmp', 'my repo with spaces')
    const resourcesPath = path.join('/opt', 'Skald App', 'resources')

    expect(resolveCoreCommand({ isPackaged: false, repoRoot, platform: 'linux' })).toEqual({
      command: path.join(repoRoot, 'core', '.venv', 'bin', 'python'),
      args: ['-m', 'skald_core']
    })
    expect(resolveCoreCommand({ isPackaged: false, repoRoot, platform: 'win32' })).toEqual({
      command: path.join(repoRoot, 'core', '.venv', 'Scripts', 'python.exe'),
      args: ['-m', 'skald_core']
    })
    expect(resolveCoreCommand({ isPackaged: true, resourcesPath, platform: 'linux' })).toEqual({
      command: path.join(resourcesPath, 'core', 'skald-core'),
      args: []
    })
    expect(resolveCoreCommand({ isPackaged: true, resourcesPath, platform: 'win32' })).toEqual({
      command: path.join(resourcesPath, 'core', 'skald-core.exe'),
      args: []
    })
  })

  it('builds core env with inherited vars and sets SKALD_STORAGE_DIR only when provided', () => {
    const userDataDir = path.join('/tmp', 'skald user data')
    const repoRoot = path.join('/tmp', 'skald repo')
    const resourcesPath = path.join('/opt', 'skald', 'resources')
    const customStorage = path.join('/mnt', 'fast disk', 'skald-models')

    const devEnv = buildCoreEnv({
      userDataDir,
      isPackaged: false,
      repoRoot,
      baseEnv: { PATH: '/usr/bin', CUSTOM_VAR: 'keep', SKALD_STORAGE_DIR: '/should/not/leak' }
    })
    expect(devEnv.SKALD_LOG_DIR).toBe(path.join(userDataDir, 'logs'))
    expect(devEnv.SKALD_DATA_DIR).toBe(userDataDir)
    expect(devEnv.SKALD_VENDOR).toBe(path.join(repoRoot, 'vendor'))
    expect(devEnv.SKALD_STORAGE_DIR).toBeUndefined()
    expect(devEnv.CUSTOM_VAR).toBe('keep')

    const prodEnv = buildCoreEnv({
      userDataDir,
      isPackaged: true,
      resourcesPath,
      storageDir: customStorage,
      baseEnv: { PATH: '/usr/bin' }
    })
    expect(prodEnv.SKALD_VENDOR).toBe(resourcesPath)
    expect(prodEnv.SKALD_STORAGE_DIR).toBe(path.resolve(customStorage))
  })

  it('uses taskkill /PID /T /F with windowsHide on win32', async () => {
    const fakeChild = new EventEmitter()
    const spawnFn = vi.fn(() => {
      queueMicrotask(() => fakeChild.emit('close', 0))
      return fakeChild as never
    })
    const killFn = vi.fn()

    await killProcessTree(1234, { platform: 'win32', spawnFn: spawnFn as never, killFn })

    expect(spawnFn).toHaveBeenCalledWith('taskkill', ['/PID', '1234', '/T', '/F'], {
      stdio: 'ignore',
      windowsHide: true
    })
    expect(killFn).not.toHaveBeenCalled()
  })
})

describe('RenderPowerSaveGuard', () => {
  it('blocks only while at least one render job is active and clears on reset', () => {
    const blocker = createFakePowerSaveBlocker()
    const guard = new RenderPowerSaveGuard(blocker)

    expect(guard.isBlocking()).toBe(false)
    guard.addJob('j_1')
    guard.addJob('j_2')
    expect(guard.isBlocking()).toBe(true)
    expect(guard.activeJobCount()).toBe(2)
    expect(blocker.starts).toEqual(['prevent-app-suspension'])

    guard.removeJob('j_1')
    expect(guard.isBlocking()).toBe(true)
    expect(blocker.stops).toEqual([])

    guard.removeJob('j_unknown')
    expect(guard.isBlocking()).toBe(true)

    guard.removeJob('j_2')
    expect(guard.isBlocking()).toBe(false)
    expect(blocker.stops).toEqual([1])

    guard.addJob('j_3')
    expect(guard.isBlocking()).toBe(true)
    guard.clear()
    expect(guard.isBlocking()).toBe(false)
    expect(guard.activeJobCount()).toBe(0)
    expect(blocker.stops).toEqual([1, 2])
  })
})

describe('CoreProcessManager with fake core', () => {
  it('exposes the expected default timeouts', () => {
    expect(DEFAULT_REQUEST_TIMEOUT_MS).toBe(30_000)
    expect(DEFAULT_SHUTDOWN_TIMEOUT_MS).toBe(3_000)
  })

  it('routes concurrent responses by id, maps RPC errors, delivers notifications, and passes env', async () => {
    const { manager, userDataDir } = createManager({
      baseEnv: { ...process.env, SKALD_TEST_INHERITED: 'yes-42' }
    })
    const events: Array<{ method: string; params: unknown }> = []
    const unsubscribe = manager.onNotification((method, params) => {
      events.push({ method, params })
    })
    manager.start()

    const [slow, fast, echo] = await Promise.all([
      manager.request<{ tag: string }>('test.delay', { ms: 60, tag: 'slow' }),
      manager.request<{ tag: string }>('test.delay', { ms: 5, tag: 'fast' }),
      manager.request<{ env: Record<string, string | undefined> }>('test.echo', { hello: 'world' })
    ])

    expect(slow.tag).toBe('slow')
    expect(fast.tag).toBe('fast')
    expect(echo.env.SKALD_LOG_DIR).toBe(path.join(userDataDir, 'logs'))
    expect(echo.env.SKALD_DATA_DIR).toBe(userDataDir)
    expect(echo.env.SKALD_STORAGE_DIR).toBeUndefined()
    expect(echo.env.SKALD_TEST_INHERITED).toBe('yes-42')

    await expect(
      manager.request('test.error', {
        message: 'Bad input',
        kind: 'epub_invalid',
        details: { file: 'a.epub' },
        hint: 'Try another file'
      })
    ).rejects.toMatchObject({
      name: 'CoreRpcError',
      code: -32000,
      message: 'Bad input',
      data: { kind: 'epub_invalid', details: { file: 'a.epub' }, hint: 'Try another file' }
    } satisfies Partial<CoreRpcError>)

    await manager.request('test.notify', { method: 'job.progress', params: { job_id: 'j_abc' } })
    expect(events).toEqual([{ method: 'job.progress', params: { job_id: 'j_abc' } }])

    unsubscribe()
    await manager.request('test.notify', { method: 'job.progress', params: { job_id: 'j_def' } })
    expect(events).toHaveLength(1)
  })

  it('handles partial lines, multiple messages per chunk, and UTF-8 split across chunks', async () => {
    const { manager } = createManager()
    const events: Array<{ method: string; params: unknown }> = []
    manager.onNotification((method, params) => {
      events.push({ method, params })
    })
    manager.start()

    const result = await manager.request<{ text: string }>('test.split_utf8_and_multi')
    expect(result.text).toBe('héllo 日本語 🎙️')

    await vi.waitFor(() => {
      expect(events).toEqual([
        { method: 'test.chunked', params: { text: 'こんにちは🎙️' } },
        { method: 'test.after', params: { ok: true } }
      ])
    })
  })

  it('logs and ignores malformed stdout lines without crashing', async () => {
    const { manager, logs } = createManager()
    manager.start()

    const result = await manager.request<{ recovered: boolean }>('test.malformed_stdout')
    expect(result.recovered).toBe(true)

    const warnings = logs.filter((entry) => entry.level === 'warn').map((entry) => entry.message)
    expect(warnings.some((m) => m.includes('malformed core stdout'))).toBe(true)
    expect(warnings.some((m) => m.includes('non-object core stdout'))).toBe(true)
    expect(warnings.some((m) => m.includes('malformed core RPC response'))).toBe(true)
  })

  it('works when core script and userData paths contain spaces', async () => {
    const spaceDir = makeTempDir('skald path with spaces ')
    const copiedScript = path.join(spaceDir, 'fake core script.mjs')
    fs.copyFileSync(FAKE_CORE_SCRIPT, copiedScript)

    const { manager } = createManager({
      userDataDir: path.join(spaceDir, 'user data dir'),
      commandOverride: { command: process.execPath, args: [copiedScript] }
    })
    manager.start()

    const info = await manager.request<{ core: string }>('system.info')
    expect(info.core).toBe('0.1.0-fake')
  })

  it('rejects only the timed-out request and ignores its late response', async () => {
    const { manager } = createManager()
    manager.start()

    const timedOut = manager.request('test.delay', { ms: 200, tag: 'late' }, { timeoutMs: 50 })
    const healthy = manager.request<{ tag: string }>('test.delay', { ms: 10, tag: 'ok' })

    await expect(timedOut).rejects.toBeInstanceOf(CoreTimeoutError)
    expect((await healthy).tag).toBe('ok')

    // Wait past the late response and confirm the core remains healthy.
    await new Promise((resolve) => setTimeout(resolve, 220))
    const after = await manager.request<{ core: string }>('system.info')
    expect(after.core).toBe('0.1.0-fake')
  })

  it('appends stderr to core.log and rotates to core.log.1 at the size cap', async () => {
    const { manager, userDataDir } = createManager({ maxLogBytes: 100 })
    manager.start()

    await manager.request('test.stderr', { text: 'A'.repeat(60) + '\n' })
    await manager.request('test.stderr', { text: 'B'.repeat(60) + '\n' })

    const logPath = path.join(userDataDir, 'logs', 'core.log')
    const rotatedPath = `${logPath}.1`
    await vi.waitFor(() => {
      expect(fs.existsSync(rotatedPath)).toBe(true)
    })
    expect(fs.readFileSync(rotatedPath, 'utf8')).toContain('A'.repeat(60))
    expect(fs.readFileSync(logPath, 'utf8')).toContain('B'.repeat(60))
  })

  it('restarts once after a crash, stays down on a second crash within 60 s, and treats shutdown cleanly', async () => {
    let clock = 1_000_000
    const { manager } = createManager({
      now: () => clock,
      crashWindowMs: 60_000
    })
    const crashes: CoreCrashEvent[] = []
    manager.onNotification((method, params) => {
      if (method === 'core.crashed') {
        crashes.push(params as CoreCrashEvent)
      }
    })
    manager.start()

    const firstEcho = await manager.request<{ pid: number }>('test.echo')

    // First crash rejects pending request, emits core.crashed(restarting: true), and restarts.
    await expect(manager.request('test.crash', { code: 42 })).rejects.toBeInstanceOf(
      CoreCrashedError
    )
    expect(crashes).toHaveLength(1)
    expect(crashes[0]).toMatchObject({ code: 42, restarting: true })
    expect(manager.getState()).toBe('running')

    const secondEcho = await manager.request<{ pid: number }>('test.echo')
    expect(secondEcho.pid).not.toBe(firstEcho.pid)

    // Second crash within 60 s stays down and preserves lastError.
    clock += 30_000
    await expect(manager.request('test.crash', { code: 7 })).rejects.toBeInstanceOf(
      CoreCrashedError
    )
    expect(crashes).toHaveLength(2)
    expect(crashes[1]).toMatchObject({ code: 7, restarting: false })
    expect(manager.getState()).toBe('failed')
    expect(manager.getLastError()).toBeInstanceOf(CoreCrashedError)
    await expect(manager.request('system.info')).rejects.toThrow(/unavailable/i)

    // Deliberate shutdown does not emit core.crashed.
    await manager.shutdown()
    expect(crashes).toHaveLength(2)
  })

  it('allows another restart if a second crash happens after the 60 s window', async () => {
    let clock = 1_000_000
    const { manager } = createManager({ now: () => clock, crashWindowMs: 60_000 })
    const crashes: CoreCrashEvent[] = []
    manager.onNotification((method, params) => {
      if (method === 'core.crashed') {
        crashes.push(params as CoreCrashEvent)
      }
    })
    manager.start()

    await expect(manager.request('test.crash', { code: 1 })).rejects.toBeInstanceOf(
      CoreCrashedError
    )
    clock += 61_000
    await expect(manager.request('test.crash', { code: 2 })).rejects.toBeInstanceOf(
      CoreCrashedError
    )

    expect(crashes).toHaveLength(2)
    expect(crashes[0].restarting).toBe(true)
    expect(crashes[1].restarting).toBe(true)
    expect(manager.getState()).toBe('running')

    await manager.shutdown()
    expect(crashes).toHaveLength(2)
  })

  it('kills the entire process tree after shutdown timeout when core hangs', async () => {
    const { manager } = createManager({ shutdownTimeoutMs: 250 })
    manager.start()

    const corePid = manager.getPid()
    expect(corePid).not.toBeNull()

    const { childPid } = await manager.request<{ childPid: number }>('test.spawn_child')
    expect(isProcessAlive(childPid)).toBe(true)

    await manager.request('test.set_hang_shutdown')
    const start = Date.now()
    await manager.shutdown()
    const elapsed = Date.now() - start

    expect(elapsed).toBeGreaterThanOrEqual(200)
    await waitForExit(corePid!)
    await waitForExit(childPid)
    expect(manager.getState()).toBe('stopped')
  })

  it('tracks render.* job ids with powerSaveBlocker and clears on finish or crash', async () => {
    const blocker = createFakePowerSaveBlocker()
    const { manager } = createManager({ powerSaveBlocker: blocker })
    manager.start()

    // Non-job render.* and non-render jobs must not block sleep.
    await manager.request('render.plan')
    await manager.request('book.import', { job_id: 'j_import1' })
    expect(manager.isPowerSaveBlocking()).toBe(false)
    expect(blocker.starts).toHaveLength(0)

    await manager.request('render.start', { job_id: 'j_render1' })
    expect(manager.isPowerSaveBlocking()).toBe(true)
    expect(blocker.starts).toHaveLength(1)

    await manager.request('test.finish_job', { job_id: 'j_render1' })
    await vi.waitFor(() => {
      expect(manager.isPowerSaveBlocking()).toBe(false)
    })
    expect(blocker.stops).toHaveLength(1)

    // Crash while a render job is active must clear the blocker.
    await manager.request('render.start', { job_id: 'j_render2' })
    expect(manager.isPowerSaveBlocking()).toBe(true)
    await expect(manager.request('test.crash', { code: 1 })).rejects.toBeInstanceOf(
      CoreCrashedError
    )
    expect(manager.isPowerSaveBlocking()).toBe(false)
    expect(blocker.stops).toHaveLength(2)
  })
})

const devCoreCommand = resolveCoreCommand({ isPackaged: false })

describe('CoreProcessManager with real dev core', () => {
  it.skipIf(!fs.existsSync(devCoreCommand.command))(
    'calls system.info on the real dev core and writes core.log',
    async () => {
      const userDataDir = makeTempDir('skald-real-core-')
      const manager = new CoreProcessManager({
        userDataDir,
        isPackaged: false
      })
      managers.push(manager)
      manager.start()

      const info = await manager.request<{
        core: string
        python: string
        lxml: string
        pydantic: string
        numpy: string
        ffmpeg: string | null
      }>('system.info')

      expect(info.core).toBeTruthy()
      expect(info.python).toBeTruthy()
      expect(info.lxml).toBeTruthy()
      expect(info.pydantic).toBeTruthy()
      expect(info.numpy).toBeTruthy()

      await manager.shutdown()
      expect(manager.getState()).toBe('stopped')
      expect(fs.existsSync(path.join(userDataDir, 'logs', 'core.log'))).toBe(true)
    },
    15_000
  )
})
