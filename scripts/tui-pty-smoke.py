#!/usr/bin/env python3
"""Exercise the built TUI through a real pseudo-terminal."""

from __future__ import annotations

import fcntl
import os
import pty
import select
import signal
import sys
import tempfile
import termios
import time


def exec_or_exit(binary: str, argv: list[str], env: dict[str, str], error_fd: int) -> None:
    """Replace the child process or report the exec failure to its parent."""
    try:
        # os.pipe() normally creates non-inheritable descriptors, but make the
        # contract explicit: the parent blocks waiting for EOF on this pipe,
        # so a successful exec must close the child writer on every supported
        # Python/runtime combination.
        flags = fcntl.fcntl(error_fd, fcntl.F_GETFD)
        fcntl.fcntl(error_fd, fcntl.F_SETFD, flags | fcntl.FD_CLOEXEC)
        os.execve(binary, argv, env)
    except OSError as error:
        try:
            os.write(error_fd, str(error).encode())
        except OSError:
            pass
        os._exit(127)


def fork_and_exec(binary: str, argv: list[str], env: dict[str, str]) -> tuple[int, int]:
    """Fork a PTY child and return its process ID and controlling descriptor."""
    error_read, error_write = os.pipe()
    pid, master = pty.fork()
    if pid == 0:
        os.close(error_read)
        exec_or_exit(binary, argv, env, error_write)

    os.close(error_write)
    try:
        # Do not wait indefinitely for EOF. Some PTY/runtime combinations can
        # retain a duplicate writer despite FD_CLOEXEC, while an exec failure
        # is reported immediately through this pipe.
        ready, _, _ = select.select([error_read], [], [], 1)
        exec_error = os.read(error_read, 4096) if ready else b""
    finally:
        os.close(error_read)
    if exec_error:
        status = wait_for_exit(pid, master, bytearray(), timeout=1)
        os.close(master)
        raise SystemExit(f"failed to exec {binary}: {exec_error.decode(errors='replace')} (status={status})")
    return pid, master


def drain(master: int, output: bytearray) -> None:
    while True:
        ready, _, _ = select.select([master], [], [], 0)
        if not ready:
            return
        try:
            data = os.read(master, 8192)
        except OSError:
            return
        if not data:
            return
        output.extend(data)


def wait_for_exit(pid: int, master: int, output: bytearray, timeout: float = 8) -> int:
    # Keep reading until exit so the child can flush its final terminal frame.
    end = time.monotonic() + timeout
    status = None
    while time.monotonic() < end:
        drain(master, output)
        waited, candidate = os.waitpid(pid, os.WNOHANG)
        if waited == pid:
            status = candidate
            drain(master, output)
            break
        time.sleep(0.05)
    if status is None:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        grace = time.monotonic() + 1
        while time.monotonic() < grace:
            waited, candidate = os.waitpid(pid, os.WNOHANG)
            if waited == pid:
                status = candidate
                drain(master, output)
                break
            time.sleep(0.05)
        if status is None:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            _, status = os.waitpid(pid, 0)
            drain(master, output)
    return status


def open_run_composer(master: int, output: bytearray) -> None:
    """Open Run through palette search, independent of catalog ordering."""
    os.write(master, b"/")
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline and b"Command palette" not in output:
        ready, _, _ = select.select([master], [], [], 0.1)
        if ready:
            try:
                output.extend(os.read(master, 8192))
            except OSError:
                break
    if b"Command palette" not in output:
        raise SystemExit(f"TUI Run palette did not render: output={bytes(output)!r}")
    os.write(master, b"run\r")
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline and b"MISSION COMPOSER \xc2\xb7 RUN" not in output:
        ready, _, _ = select.select([master], [], [], 0.1)
        if ready:
            try:
                output.extend(os.read(master, 8192))
            except OSError:
                break
    if b"MISSION COMPOSER \xc2\xb7 RUN" not in output:
        raise SystemExit(f"TUI Run composer did not render: output={bytes(output)!r}")


def submit_run_form(master: int, output: bytearray) -> None:
    """Accept all current optional Run fields without a fixed flag count."""
    for _ in range(32):
        time.sleep(0.03)
        os.write(master, b"\r")
        ready, _, _ = select.select([master], [], [], 0.1)
        if ready:
            try:
                output.extend(os.read(master, 8192))
            except OSError:
                break
        if b"LIVE ROUTING" in output or b"Running" in output:
            break


def run(binary: str, args: list[str], rows: int, columns: int, mouse: bool, secret_probe: bool = False, home: str | None = None, term: str | None = None, command: list[str] | None = None) -> None:
    home_context = tempfile.TemporaryDirectory(prefix="veto-tui-pty-") if home is None else None
    selected_home = home if home is not None else home_context.name
    try:
        env = os.environ.copy()
        env.update({"HOME": selected_home, "NO_COLOR": "1"})
        if term is not None:
            env["TERM"] = term
        argv = [binary, "tui", *args] if command is None else [binary, *command]
        pid, master = fork_and_exec(binary, argv, env)

        try:
            termios.tcsetwinsize(master, (rows, columns))
            output = bytearray()

            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                ready, _, _ = select.select([master], [], [], 0.2)
                if ready:
                    try:
                        output.extend(os.read(master, 8192))
                    except OSError:
                        break
                if b"COMMAND CENTER" in output:
                    break
            time.sleep(0.2)

            if secret_probe:
                # Fleet → Add provider. Printable home keys start a mission.
                for keys, marker in [
                    (b"\x06", b"Add provider."),
                    (b"a", b"LOGIN"),
                    (b"\r\r", b"API KEY"),
                    (b"smoke-secret", "•••".encode()),
                ]:
                    os.write(master, keys)
                    deadline = time.monotonic() + 3
                    while marker not in output and time.monotonic() < deadline:
                        if select.select([master], [], [], 0.1)[0]:
                            drain(master, output)
                    if marker not in output:
                        raise SystemExit(f"TUI login probe did not render {marker!r}")
                # The first escape leaves the focused field; the second
                # cancels the form. Keep the final quit outside the modal so
                # the smoke test exercises the normal cleanup path.
                os.write(master, b"\x1b\x1b")
            else:
                os.write(master, b"/")
                palette_deadline = time.monotonic() + 2
                while time.monotonic() < palette_deadline and b"Command palette" not in output:
                    ready, _, _ = select.select([master], [], [], 0.1)
                    if ready:
                        drain(master, output)
                if b"Command palette" not in output:
                    raise SystemExit(f"command palette did not render after '/': output={bytes(output)!r}")
                os.write(master, b"\x1b")
                time.sleep(0.1)
                os.write(master, b"?")
                time.sleep(0.15)
                os.write(master, b"?")
                if mouse:
                    os.write(master, b"\x1b[<35;3;2M")
            time.sleep(0.15)
            # Ctrl-C is the documented emergency escape hatch and remains
            # valid even if the form cancellation above is still settling.
            os.write(master, b"\x03")

            status = wait_for_exit(pid, master, output)
            if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != 0:
                raise SystemExit(f"TUI exited unsuccessfully: status={status} output={bytes(output)!r}")
            if b"\x1b[?1049h" not in output or b"\x1b[?1049l" not in output:
                raise SystemExit(f"TUI did not enter/leave alternate screen: output={bytes(output)!r}")
            # A terminal too short to fit the full command list (e.g. the
            # 12-row onboarding check) renders a condensed home view instead;
            # its "Enter compose" / "Tab views" hint line is the equivalent
            # evidence that the shell rendered rather than crashing.
            has_shell = b"COMMANDS" in output or b"COMMAND CENTER" in output or b"COMPOSER" in output
            has_condensed_shell = b"Enter compose" in output and b"Tab views" in output
            if not (b"VETO" in output or b"LOCAL AI CONTROL PLANE" in output) or not (has_shell or has_condensed_shell):
                raise SystemExit(f"TUI did not render its command shell: output={bytes(output)!r}")
            if secret_probe and b"smoke-secret" in output:
                raise SystemExit("TUI login form leaked the probe secret into terminal output")
        finally:
            os.close(master)
    finally:
        if home_context is not None:
            home_context.cleanup()


def run_execution(binary: str, home: str) -> None:
    """Exercise a complete Run flow against the fake provider."""
    env = os.environ.copy()
    env.update({"HOME": home, "NO_COLOR": "1"})
    pid, master = fork_and_exec(binary, [binary, "tui", "--reduce-motion", "--no-color", "--no-mouse"], env)

    output = bytearray()
    try:
        termios.tcsetwinsize(master, (24, 100))
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.2)
            if ready:
                try:
                    chunk = os.read(master, 8192)
                except OSError:
                    break
                if not chunk:
                    break
                output.extend(chunk)
                if b"COMMAND CENTER" in output and b"Enter compose" in output:
                    break
        if b"COMMAND CENTER" not in output or b"Enter compose" not in output:
            raise SystemExit(f"TUI Run shell did not become ready: output={bytes(output)!r}")

        # Search for Run instead of relying on its palette position.
        open_run_composer(master, output)
        os.write(master, b"summarize this example\r")
        submit_run_form(master, output)

        execution_output_seen = False
        execution_completed = False
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.2)
            if ready:
                try:
                    chunk = os.read(master, 8192)
                except OSError:
                    break
                if not chunk:
                    break
                output.extend(chunk)
                execution_output_seen = b"SMOKE EXECUTION OK" in output
                # The renderer rewrites only changed cells, so a label and its
                # new value need not be adjacent in the byte stream.
                execution_completed = b"task completed" in output
                if execution_output_seen or execution_completed:
                    break
        if not execution_output_seen and not execution_completed:
            raise SystemExit(f"TUI Run did not reach fake-provider output: output={bytes(output)!r}")
        if not (b"LIVE ROUTING" in output or b"route." in output or b"winner" in output):
            raise SystemExit(f"TUI Run did not render live routing evidence: output={bytes(output)!r}")
        os.write(master, b"\x03")

        status = wait_for_exit(pid, master, output)
        if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != 0:
            raise SystemExit(f"TUI Run exited unsuccessfully: status={status} output={bytes(output)!r}")
    finally:
        os.close(master)


def run_cancellation(binary: str, home: str) -> None:
    """Exercise cancellation while a fake-provider admission is pending."""
    env = os.environ.copy()
    env.update({"HOME": home, "NO_COLOR": "1"})
    pid, master = fork_and_exec(binary, [binary, "tui", "--reduce-motion", "--no-color", "--no-mouse"], env)

    output = bytearray()
    try:
        termios.tcsetwinsize(master, (24, 100))
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.2)
            if ready:
                try:
                    output.extend(os.read(master, 8192))
                except OSError:
                    break
                if b"COMMAND CENTER" in output and b"Enter compose" in output:
                    break
        if b"COMMAND CENTER" not in output or b"Enter compose" not in output:
            raise SystemExit(f"TUI cancellation shell did not become ready: output={bytes(output)!r}")

        # Select Run, submit a task that only the delayed fake model accepts,
        # then cancel while the admission request is still in flight.
        request_signal = os.path.join(home, ".veto", "fake-provider-request.received")
        try:
            os.unlink(request_signal)
        except FileNotFoundError:
            pass
        open_run_composer(master, output)
        os.write(master, b"debug this example\r")
        submit_run_form(master, output)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not os.path.exists(request_signal):
            ready, _, _ = select.select([master], [], [], 0.1)
            if ready:
                try:
                    output.extend(os.read(master, 8192))
                except OSError:
                    break
        if not os.path.exists(request_signal):
            raise SystemExit(f"fake provider did not receive cancellation request: output={bytes(output)!r}")
        os.write(master, b"\x1b")

        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.2)
            if ready:
                try:
                    output.extend(os.read(master, 8192))
                except OSError:
                    break
                if b"action cancelled" in output:
                    break
        if b"action cancelled" not in output:
            raise SystemExit(f"TUI Run cancellation was not rendered: output={bytes(output)!r}")
        os.write(master, b"\x03")

        status = wait_for_exit(pid, master, output)
        if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != 0:
            raise SystemExit(f"TUI cancellation exited unsuccessfully: status={status} output={bytes(output)!r}")
    finally:
        os.close(master)


def run_route(binary: str, home: str) -> None:
    """Exercise a complete Route flow through the TUI composer."""
    env = os.environ.copy()
    env.update({"HOME": home, "NO_COLOR": "1"})
    pid, master = fork_and_exec(binary, [binary, "tui", "--reduce-motion", "--no-color", "--no-mouse"], env)

    output = bytearray()
    try:
        termios.tcsetwinsize(master, (24, 100))
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.2)
            if ready:
                try:
                    chunk = os.read(master, 8192)
                except OSError:
                    break
                if not chunk:
                    break
                output.extend(chunk)
                if b"COMMAND CENTER" in output and b"Enter compose" in output:
                    break
        if b"COMMAND CENTER" not in output or b"Enter compose" not in output:
            raise SystemExit(f"TUI Route shell did not become ready: output={bytes(output)!r}")

        # Activate Route through its documented Ctrl+R shortcut before
        # submitting the objective; navigation alone must not mask a dead
        # action, and this avoids coupling the route smoke to Run-only flags.
        os.write(master, b"\x12")
        composer_deadline = time.monotonic() + 2
        while time.monotonic() < composer_deadline and b"MISSION COMPOSER" not in output:
            ready, _, _ = select.select([master], [], [], 0.1)
            if ready:
                try:
                    output.extend(os.read(master, 8192))
                except OSError:
                    break
        if b"MISSION COMPOSER" not in output:
            raise SystemExit(f"TUI Route composer did not render after shortcut: output={bytes(output)!r}")
        os.write(master, b"route this example\r")
        # Advance through the current form until it starts. The Run catalog is
        # intentionally extensible, so a fixed field count turns a harmless
        # new optional flag into a false-negative PTY failure.
        for _ in range(32):
            time.sleep(0.03)
            os.write(master, b"\r")
            ready, _, _ = select.select([master], [], [], 0.1)
            if ready:
                try:
                    output.extend(os.read(master, 8192))
                except OSError:
                    break
            if b"LIVE ROUTING" in output:
                break

        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.2)
            if ready:
                try:
                    chunk = os.read(master, 8192)
                except OSError:
                    break
                if not chunk:
                    break
                output.extend(chunk)
                if b"LIVE ROUTING" in output and (b"winner" in output or b"completed" in output):
                    break
        if b"LIVE ROUTING" not in output or not (b"winner" in output or b"completed" in output):
            raise SystemExit(f"TUI Route did not render completion evidence: output={bytes(output)!r}")
        os.write(master, b"\x03")

        status = wait_for_exit(pid, master, output)
        if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != 0:
            raise SystemExit(f"TUI Route exited unsuccessfully: status={status} output={bytes(output)!r}")
    finally:
        os.close(master)


def run_resize(binary: str, home: str | None = None) -> None:
    home_context = tempfile.TemporaryDirectory(prefix="veto-tui-resize-") if home is None else None
    selected_home = home if home is not None else home_context.name
    try:
        env = os.environ.copy()
        env.update({"HOME": selected_home, "NO_COLOR": "1"})
        pid, master = fork_and_exec(binary, [binary, "tui", "--reduce-motion", "--no-color", "--no-mouse"], env)

        output = bytearray()
        try:
            termios.tcsetwinsize(master, (24, 100))
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline and b"COMMAND CENTER" not in output:
                ready, _, _ = select.select([master], [], [], 0.2)
                if ready:
                    try:
                        output.extend(os.read(master, 8192))
                    except OSError:
                        break
            termios.tcsetwinsize(master, (12, 40))
            time.sleep(0.3)
            drain(master, output)
            termios.tcsetwinsize(master, (24, 100))
            time.sleep(0.5)
            drain(master, output)
            os.write(master, b"\x03")

            status = wait_for_exit(pid, master, output)
            if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != 0:
                raise SystemExit(f"TUI resize exited unsuccessfully: status={status} output={bytes(output)!r}")
        finally:
            os.close(master)
    finally:
        if home_context is not None:
            home_context.cleanup()


def run_plan(binary: str, home: str) -> None:
    env = os.environ.copy()
    env.update({"HOME": home, "NO_COLOR": "1"})
    pid, master = fork_and_exec(binary, [binary, "tui", "--reduce-motion", "--no-color", "--no-mouse"], env)

    output = bytearray()
    try:
        termios.tcsetwinsize(master, (24, 100))
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.2)
            if ready:
                try:
                    output.extend(os.read(master, 8192))
                except OSError:
                    break
                if b"COMMAND CENTER" in output and b"Enter compose" in output:
                    break
        if b"COMMAND CENTER" not in output or b"Enter compose" not in output:
            raise SystemExit(f"TUI Execute plan shell did not become ready: output={bytes(output)!r}")

        # Open Execute plan through the palette, choose the safe plan name,
        # accept default flags, and verify the step reaches the Runner.
        os.write(master, b"/")
        palette_deadline = time.monotonic() + 2
        while time.monotonic() < palette_deadline and b"Command palette" not in output:
            ready, _, _ = select.select([master], [], [], 0.1)
            if ready:
                try:
                    output.extend(os.read(master, 8192))
                except OSError:
                    break
        if b"Command palette" not in output:
            raise SystemExit(f"TUI Execute plan palette did not render: output={bytes(output)!r}")
        for _ in range(4):
            os.write(master, b"j")
            time.sleep(0.05)
        os.write(master, b"\r")
        composer_deadline = time.monotonic() + 2
        while time.monotonic() < composer_deadline and b"MISSION COMPOSER \xc2\xb7 EXEC" not in output:
            ready, _, _ = select.select([master], [], [], 0.1)
            if ready:
                try:
                    output.extend(os.read(master, 8192))
                except OSError:
                    break
        if b"MISSION COMPOSER \xc2\xb7 EXEC" not in output:
            raise SystemExit(f"TUI Execute plan composer did not render: output={bytes(output)!r}")
        os.write(master, b"smoke-plan.md\r")
        for _ in range(6):
            time.sleep(0.03)
            os.write(master, b"\r")

        execution_output_seen = False
        execution_completed = False
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.2)
            if ready:
                try:
                    chunk = os.read(master, 8192)
                except OSError:
                    break
                if not chunk:
                    break
                output.extend(chunk)
                execution_output_seen = b"SMOKE EXECUTION OK" in output and b"OUTPUT" in output
                # The output pane can stay scrolled out of a small terminal, so
                # the plan summary counts as evidence too. The TUI renders
                # "N step(s) completed, M failed" when a step fails, so require
                # the clean single-step summary rather than any completion.
                execution_completed = (
                    b"1 step(s) completed" in output
                    and b"step(s) completed, " not in output
                )
                if execution_output_seen or execution_completed:
                    break
        if not execution_output_seen and not execution_completed:
            raise SystemExit(f"TUI Execute plan did not reach visible Runner output: output={bytes(output)!r}")
        os.write(master, b"\x03")

        status = wait_for_exit(pid, master, output)
        if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != 0:
            raise SystemExit(f"TUI Execute plan exited unsuccessfully: status={status} output={bytes(output)!r}")
    finally:
        os.close(master)


def main() -> int:
    if len(sys.argv) not in (2, 4) or (len(sys.argv) == 4 and sys.argv[2] != "--execution-home"):
        print(f"usage: {sys.argv[0]} VETO_BINARY [--execution-home HOME]", file=sys.stderr)
        return 2
    run(sys.argv[1], ["--reduce-motion", "--no-color", "--no-mouse"], 24, 80, False, True)
    run(sys.argv[1], ["--reduce-motion", "--no-color", "--no-mouse"], 12, 40, False)
    run(sys.argv[1], ["--reduce-motion", "--no-color"], 24, 80, True)
    run(sys.argv[1], [], 24, 80, False, command=[])
    for term in ("xterm-256color", "screen-256color", "vt100", "dumb"):
        run(sys.argv[1], ["--reduce-motion", "--no-color", "--no-mouse"], 24, 80, False, term=term)
    run(sys.argv[1], ["--screen-reader"], 24, 80, False, term="dumb")
    run_resize(sys.argv[1])
    if len(sys.argv) == 4:
        run_route(sys.argv[1], sys.argv[3])
        run_cancellation(sys.argv[1], sys.argv[3])
        run_execution(sys.argv[1], sys.argv[3])
        run_plan(sys.argv[1], sys.argv[3])
    print("TUI PTY smoke passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
