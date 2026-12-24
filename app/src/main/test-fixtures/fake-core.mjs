import { spawn } from 'child_process'
import readline from 'readline'

let hangOnShutdown = false
const children = []

function writeJson(payload) {
  process.stdout.write(`${JSON.stringify(payload)}\n`)
}

function respond(id, result) {
  writeJson({ jsonrpc: '2.0', id, result })
}

function respondError(id, code, message, data) {
  writeJson({ jsonrpc: '2.0', id, error: { code, message, data } })
}

function notify(method, params) {
  writeJson({ jsonrpc: '2.0', method, params })
}

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity })

rl.on('line', (line) => {
  if (!line.trim()) {
    return
  }

  let msg
  try {
    msg = JSON.parse(line)
  } catch {
    return
  }

  const { id, method, params = {} } = msg

  switch (method) {
    case 'system.info':
      respond(id, {
        core: '0.1.0-fake',
        python: '3.12.0',
        lxml: '6.1.3',
        pydantic: '2.14.3',
        numpy: '2.5.4',
        ffmpeg: null
      })
      return

    case 'system.shutdown':
      if (hangOnShutdown) {
        return
      }
      respond(id, { ok: true })
      process.exit(0)
      return

    case 'test.echo':
      respond(id, {
        params,
        pid: process.pid,
        env: {
          SKALD_LOG_DIR: process.env.SKALD_LOG_DIR,
          SKALD_DATA_DIR: process.env.SKALD_DATA_DIR,
          SKALD_STORAGE_DIR: process.env.SKALD_STORAGE_DIR,
          SKALD_VENDOR: process.env.SKALD_VENDOR,
          SKALD_TEST_INHERITED: process.env.SKALD_TEST_INHERITED
        }
      })
      return

    case 'test.split_utf8_and_multi': {
      const notifBytes = Buffer.from(
        `${JSON.stringify({ jsonrpc: '2.0', method: 'test.chunked', params: { text: 'こんにちは🎙️' } })}\n`,
        'utf8'
      )
      const respBytes = Buffer.from(
        `${JSON.stringify({ jsonrpc: '2.0', id, result: { text: 'héllo 日本語 🎙️' } })}\n`,
        'utf8'
      )
      const secondNotif = Buffer.from(
        `${JSON.stringify({ jsonrpc: '2.0', method: 'test.after', params: { ok: true } })}\n`,
        'utf8'
      )
      const combined = Buffer.concat([respBytes, secondNotif])
      // Split inside a 3-byte UTF-8 sequence in the first notification.
      const splitAt = notifBytes.indexOf(0xe3) + 1
      process.stdout.write(notifBytes.subarray(0, splitAt))
      setTimeout(() => {
        process.stdout.write(notifBytes.subarray(splitAt))
        setTimeout(() => {
          // Two JSON messages in a single stdout chunk.
          process.stdout.write(combined)
        }, 10)
      }, 10)
      return
    }

    case 'test.malformed_stdout':
      process.stdout.write('{not valid json\n')
      process.stdout.write('[1,2,3]\n')
      process.stdout.write('   \n')
      process.stdout.write(`${JSON.stringify({ jsonrpc: '2.0', id })}\n`)
      respond(id, { recovered: true })
      return

    case 'test.delay':
      setTimeout(
        () => {
          respond(id, { waitedMs: params.ms ?? 0, tag: params.tag ?? null })
        },
        Number(params.ms ?? 50)
      )
      return

    case 'test.error':
      respondError(id, params.code ?? -32000, params.message ?? 'boom', {
        kind: params.kind ?? 'internal',
        details: params.details ?? null,
        hint: params.hint ?? null
      })
      return

    case 'test.notify':
      notify(params.method ?? 'test.event', params.params ?? {})
      respond(id, { ok: true })
      return

    case 'test.stderr':
      process.stderr.write(String(params.text ?? ''))
      respond(id, { ok: true })
      return

    case 'test.crash':
      if (params.stderr) {
        process.stderr.write(String(params.stderr))
      }
      process.exit(Number(params.code ?? 1))
      return

    case 'test.spawn_child': {
      const child = spawn(process.execPath, ['-e', 'setInterval(() => {}, 60000)'], {
        stdio: 'ignore'
      })
      children.push(child)
      respond(id, { childPid: child.pid })
      return
    }

    case 'test.set_hang_shutdown':
      hangOnShutdown = true
      respond(id, { ok: true })
      return

    case 'render.start':
      respond(id, { job_id: params.job_id })
      return

    case 'render.resume':
      respond(id, { job_id: params.job_id })
      return

    case 'render.rerender':
      respond(id, { job_id: params.job_id })
      return

    case 'render.status':
      respond(id, { job_id: params.job_id, status: 'running' })
      return

    case 'render.plan':
      respond(id, { chunks: 5 })
      return

    case 'book.import':
      respond(id, { job_id: params.job_id })
      return

    case 'test.finish_job':
      notify('job.finished', { job_id: params.job_id, status: params.status ?? 'succeeded' })
      respond(id, { ok: true })
      return

    default:
      respondError(id, -32601, `Method not found: ${method}`, {
        kind: 'internal',
        details: null,
        hint: null
      })
  }
})
