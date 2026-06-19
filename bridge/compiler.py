"""
Compiler Module.

Handles compilation of MQL5 source files (.mq5) to executable (.ex5) using MetaEditor.
"""

import subprocess
import time
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

from .config import Config, get_config


@dataclass
class CompilationResult:
    """Result of a compilation attempt."""
    success: bool
    source_file: Path
    output_file: Optional[Path]
    errors: list[str]
    warnings: list[str]
    compile_time: float  # seconds


class Compiler:
    """
    Compiles MQL5 source files using MetaEditor64.exe.

    MetaEditor CLI usage:
        metaeditor64.exe /compile:"path\\to\\file.mq5" [/log:"path\\to\\log.txt"] [/include:"path"]
    """

    def __init__(self, config: Optional[Config] = None):
        """Initialize the compiler."""
        self.config = config or get_config()

    def compile(
        self,
        source_file: Path,
        log_file: Optional[Path] = None,
        include_paths: Optional[list[Path]] = None,
        timeout: int = 60
    ) -> CompilationResult:
        """
        Compile an MQL5 source file.

        Args:
            source_file: Path to .mq5 file
            log_file: Optional path for compilation log
            include_paths: Additional include directories
            timeout: Compilation timeout in seconds

        Returns:
            CompilationResult with success status, errors, and warnings
        """
        start_time = time.time()

        source_file = Path(source_file)
        if not source_file.exists():
            return CompilationResult(
                success=False,
                source_file=source_file,
                output_file=None,
                errors=[f"Source file not found: {source_file}"],
                warnings=[],
                compile_time=0.0
            )

        # Build command
        cmd = [str(self.config.mt5_metaeditor_path)]
        cmd.append(f'/compile:"{source_file}"')

        # Add log file
        if log_file is None:
            log_file = source_file.with_suffix('.log')
        cmd.append(f'/log:"{log_file}"')

        # Add include paths
        if include_paths:
            for inc_path in include_paths:
                cmd.append(f'/include:"{inc_path}"')

        # Note: Do NOT add the default MQL5 include path here.
        # MetaEditor auto-resolves includes relative to the data folder.
        # Adding /include: with the Include folder causes double-nesting
        # (e.g., Include/Include/Trade/Trade.mqh)

        # Run compilation
        try:
            # MetaEditor needs shell=True on Windows for proper path handling
            full_cmd = " ".join(cmd)
            process = subprocess.run(
                full_cmd,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=str(source_file.parent)
            )
        except subprocess.TimeoutExpired:
            return CompilationResult(
                success=False,
                source_file=source_file,
                output_file=None,
                errors=["Compilation timed out"],
                warnings=[],
                compile_time=timeout
            )
        except Exception as e:
            return CompilationResult(
                success=False,
                source_file=source_file,
                output_file=None,
                errors=[f"Compilation failed: {str(e)}"],
                warnings=[],
                compile_time=time.time() - start_time
            )

        compile_time = time.time() - start_time

        # Parse log file for results
        errors, warnings = self._parse_log_file(log_file)

        # Check if .ex5 file was created
        output_file = source_file.with_suffix('.ex5')
        success = output_file.exists() and len(errors) == 0

        return CompilationResult(
            success=success,
            source_file=source_file,
            output_file=output_file if success else None,
            errors=errors,
            warnings=warnings,
            compile_time=compile_time
        )

    def compile_strategy(self, strategy_name: str) -> CompilationResult:
        """
        Compile a strategy from the AIGenerated folder.

        Args:
            strategy_name: Name of the strategy (without .mq5 extension)

        Returns:
            CompilationResult
        """
        source_file = self.config.mql5_experts_folder / "AIGenerated" / f"{strategy_name}.mq5"
        return self.compile(source_file)

    def _parse_log_file(self, log_file: Path) -> tuple[list[str], list[str]]:
        """
        Parse MetaEditor compilation log file.

        Returns:
            Tuple of (errors, warnings)
        """
        errors = []
        warnings = []

        if not log_file.exists():
            # Brief wait for file system sync
            time.sleep(0.05)
            if not log_file.exists():
                return errors, warnings

        try:
            # MetaEditor logs are UTF-16 encoded
            content = log_file.read_text(encoding='utf-16')
        except UnicodeError:
            try:
                content = log_file.read_text(encoding='utf-8')
            except Exception:
                return errors, warnings

        for line in content.splitlines():
            line = line.strip()
            if not line:
                continue

            # Parse error/warning lines
            # Format: file.mq5(line,col) : error/warning N: message
            lower_line = line.lower()

            if ': error' in lower_line or 'error:' in lower_line:
                errors.append(line)
            elif ': warning' in lower_line or 'warning:' in lower_line:
                warnings.append(line)
            elif 'cannot open' in lower_line:
                errors.append(line)
            elif 'compilation error' in lower_line:
                errors.append(line)

        return errors, warnings

    def get_last_compile_log(self, strategy_name: str) -> Optional[str]:
        """
        Get the last compilation log for a strategy.

        Args:
            strategy_name: Name of the strategy

        Returns:
            Log content or None
        """
        log_file = self.config.mql5_experts_folder / "AIGenerated" / f"{strategy_name}.log"
        if log_file.exists():
            try:
                return log_file.read_text(encoding='utf-16')
            except UnicodeError:
                try:
                    return log_file.read_text(encoding='utf-8')
                except Exception:
                    pass
        return None

    def check_syntax(self, source_file: Path) -> CompilationResult:
        """
        Check syntax without full compilation (uses same compile method).

        Args:
            source_file: Path to .mq5 file

        Returns:
            CompilationResult
        """
        # MetaEditor doesn't have a separate syntax check mode,
        # so we use regular compilation
        return self.compile(source_file)

    def clean_compiled_files(self, strategy_name: str) -> bool:
        """
        Remove compiled .ex5 and log files for a strategy.

        Args:
            strategy_name: Name of the strategy

        Returns:
            True if files were cleaned
        """
        base_path = self.config.mql5_experts_folder / "AIGenerated" / strategy_name
        cleaned = False

        for ext in ['.ex5', '.log']:
            file_path = base_path.with_suffix(ext)
            if file_path.exists():
                file_path.unlink()
                cleaned = True

        return cleaned
