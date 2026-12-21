"""Pure result counting and formatting shared by processing and run analytics."""


def format_elapsed(seconds: float) -> str:
    """Format elapsed seconds as HH:MM:SS."""
    total_seconds = max(0, int(seconds))
    h, rem = divmod(total_seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def format_speed(speed_x: float | None) -> str:
    """Format an effective pipeline speed multiplier."""
    if speed_x is None or speed_x <= 0:
        return "N/A"
    return f"{speed_x:.2f}x"


def get_batch_counts(results: list[dict]) -> tuple[int, int, int]:
    """Count success, skipped, and failed results for the batch summary."""
    success_count = 0
    skipped_count = 0
    failed_count = 0
    for result in results:
        status = result.get("status")
        if status == "success":
            success_count += 1
        elif status == "skipped":
            skipped_count += 1
        elif status in {"failed", "not_found"}:
            failed_count += 1
    return success_count, skipped_count, failed_count


def has_speed_metrics(result: dict) -> bool:
    """Return whether a result can contribute to aggregate batch speed."""
    return result.get("status") == "success" and (result.get("duration_sec") or 0) > 0 and (result.get("elapsed_sec") or 0) > 0


def get_speed_rows(results: list[dict]) -> list[dict]:
    """Select results that can contribute to an aggregate batch speed."""
    speed_rows = []
    for result in results:
        if has_speed_metrics(result):
            speed_rows.append(result)
    return speed_rows


def format_batch_speed(batch_speed: float | None) -> str:
    """Format the aggregate batch speed value for summary output."""
    return f"{batch_speed:.2f}x" if batch_speed and batch_speed > 0 else "N/A"


def format_batch_result_row(result: dict) -> str:
    """Format one result row for the batch summary output."""
    input_name = result.get("input").name if result.get("input") else "unknown"
    output_obj = result.get("output")
    output_name = output_obj.name if output_obj else "-"
    status_text = str(result.get("status", "unknown")).upper()
    speed_text = format_speed(result.get("speed_x"))
    return f"     - {input_name} -> {status_text} (speed: {speed_text}, output: {output_name})"


def calculate_batch_speed(speed_rows: list[dict]) -> float | None:
    """Calculate aggregate throughput for successful results."""
    total_src_sec = 0.0
    total_elapsed_sec = 0.0
    for result in speed_rows:
        total_src_sec += float(result.get("duration_sec") or 0.0)
        total_elapsed_sec += float(result.get("elapsed_sec") or 0.0)
    if total_elapsed_sec <= 0:
        return None
    return total_src_sec / total_elapsed_sec
