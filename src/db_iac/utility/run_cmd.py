import subprocess
import sys
import traceback
from dataclasses import dataclass
from loguru import logger

logger.remove()

LOG_FORMAT = (
    "<level>{level: <8}</level> | "
    "<cyan>{time:YYYY-MM-DD HH:mm:ss}</cyan> | "
    "<level>{message}</level>"
)

logger.level("RUN_CMD", no=15, color="<yellow><bold>", icon="⚡")
logger.level("STEP", no=16, color="<blue><bold>", icon="🔷")
logger.level("SUB_STEP", no=17, color="<green>", icon="  ➜")

logger.add(
    sys.stderr,
    format=LOG_FORMAT,
    colorize=True,
    level=0,
)


class DeploymentError(Exception):
    """Custom exception for deployment errors."""

    pass


@dataclass
class CommandResult:
    """Result of a command execution."""

    success: bool
    return_code: int
    output: str
    error: str = ""


def run_cmd(message: str) -> None:
    """Log a command execution message."""
    logger.log("RUN_CMD", message)


def step(message: str) -> None:
    """Log a step header."""
    logger.log("STEP", message)


def sub_step(message: str) -> None:
    """Log a sub-step message."""
    logger.log("SUB_STEP", message)


def info(message: str) -> None:
    """Log an informational message."""
    logger.info(message)


def warning(message: str) -> None:
    """Log a warning message."""
    logger.warning(message)


def error(message: str) -> None:
    """Log an error message."""
    logger.error(message)


def success(message: str) -> None:
    """Log a success message."""
    logger.log("SUCCESS", message)


def run_command(command: str, timeout: int = 60, stream: bool = True) -> None:
    """Execute a shell command, streaming output to logger.

    Args:
        command: The shell command to execute.
        timeout: Timeout in seconds. Defaults to 60.
        stream: If True, stream output to logger. If False, capture silently.

    Raises:
        DeploymentError: On timeout or command failure.
    """
    try:
        info(f"Executing: {command} (timeout: {timeout}s)")

        process = subprocess.Popen(
            command,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            universal_newlines=True,
        )

        output_lines = []
        try:
            while True:
                output = process.stdout.readline()  # type:ignore
                if output == "" and process.poll() is not None:
                    break
                if output:
                    output_lines.append(output.rstrip())
                    if stream:
                        sub_step(output.rstrip())

            return_code = process.wait(timeout=timeout)
            if return_code != 0:
                full_output = "\n".join(output_lines)
                error(f"Command failed (code {return_code}): {command}")
                raise DeploymentError(
                    f"Command failed: '{command}'\nOutput: {full_output}"
                )

        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            error(f"Timeout ({timeout}s): {command}")
            raise DeploymentError(f"Timeout expired for command: '{command}'")

        success(f"Command completed: {command}")

    except DeploymentError:
        raise
    except Exception as e:
        traceback.print_exc()
        raise e


def run_command_result(
    command: str, timeout: int = 60, stream: bool = True
) -> CommandResult:
    """Execute a shell command and return the result.

    Does not raise exceptions. Returns CommandResult with status.

    Args:
        command: The shell command to execute.
        timeout: Timeout in seconds. Defaults to 60.
        stream: If True, stream output to logger during execution.

    Returns:
        CommandResult with success, return_code, output, and error.
    """
    try:
        info(f"Executing: {command} (timeout: {timeout}s)")

        process = subprocess.Popen(
            command,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            universal_newlines=True,
        )

        output_lines = []
        try:
            while True:
                output = process.stdout.readline()  # type:ignore
                if output == "" and process.poll() is not None:
                    break
                if output:
                    output_lines.append(output.rstrip())
                    if stream:
                        sub_step(output.rstrip())

            return_code = process.wait(timeout=timeout)
            full_output = "\n".join(output_lines)

            if return_code == 0:
                success(f"Command completed: {command}")
                return CommandResult(
                    success=True, return_code=return_code, output=full_output
                )
            else:
                error(f"Command failed (code {return_code}): {command}")
                return CommandResult(
                    success=False,
                    return_code=return_code,
                    output=full_output,
                    error=f"Exit code: {return_code}",
                )

        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            error(f"Timeout ({timeout}s): {command}")
            return CommandResult(
                success=False,
                return_code=-1,
                output="\n".join(output_lines),
                error=f"Timeout after {timeout}s",
            )

    except Exception as e:
        error(f"Unexpected error: {command} - {e}")
        return CommandResult(success=False, return_code=-1, output="", error=str(e))
