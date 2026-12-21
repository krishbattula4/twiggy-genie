import { spawnSync } from 'node:child_process'
import process from 'node:process'

const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : 'python'
const result = spawnSync(python, ['-m', 'testing'], { cwd: '../backend', stdio: 'inherit' })
if (result.error) throw result.error
process.exitCode = result.status ?? 1
