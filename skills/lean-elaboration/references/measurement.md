# Build measurement

Adapted for agent-workbench. See [sources and changes](../NOTICE.md).

## Define comparable runs

Record the actual revision, dirty state, Lean and dependency versions, targets, host, timing tool, cache state, and job count. Inspect the default Lake targets and root imports to determine coverage. Use the project's cache preparation and project-only rebuild procedures if available. Measure dependency initialization separately. Preserve pinned dependencies and shared caches, and avoid concurrent writers to the same artifacts. Use an isolated checkout if the project already supports that setup.

## Time and capture the output

Use the same installed timing tool for baseline and comparison. If GNU time is available in a POSIX shell, run `/usr/bin/time -v <project-build-command>` and capture output in a fresh log. In PowerShell, a wall-clock alternative is:

```powershell
$benchmarkTimer = [System.Diagnostics.Stopwatch]::StartNew()
lake build Project.Module *> $benchmarkLog
$benchmarkExitCode = $LASTEXITCODE
$benchmarkTimer.Stop()
$benchmarkTimer.Elapsed.TotalSeconds
```

Replace the example target with the actual command and set `$benchmarkLog` to a fresh path before running. Record the native exit code, warnings, target coverage, and any available CPU or memory measurements. If dependency builds occur unexpectedly, record the scope difference and reestablish comparable cache conditions before attributing changes to project elaboration.

## Interpret the log

Treat slow jobs in a parallel build as candidates for focused profiling. Recheck a small number serially with warm imports. Summed job elapsed times measure durations of recorded jobs, which may overlap. Use process CPU accounting for CPU measurements. A saving off the dependency critical path can improve throughput while leaving wall time unchanged.

Compare matched runs and repeat when variance could account for the reported effect. Include scope, timings, memory if measured, warnings, and comparability limits in the report.
